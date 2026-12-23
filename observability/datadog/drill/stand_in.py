"""F13b offline drill: stands in for both the adapter and Datadog, on a network with no route out (research R13).

It serves sample counters as the adapter would, takes the Agent's metrics, logs and traces, and posts one sample trace to
the Agent. Exit 0 only when both totals, both log lines and the trace arrived, else 1. It shows what the Agent sends,
not what Datadog accepts. Standard library only.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import gzip
import json
import sys
import threading
import time
import urllib.request
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent / "samples"
ADAPTER_PORT = 9404
INTAKE_PORT = 8080
AGENT_TRACES = "http://datadog-agent:8126/v0.4/traces"
TIMEOUT_S = 150
SPAN_NAME = "drill.sample.span"
# What has to reach the intake, by the path of the request that must carry it.
EXPECTED = {
    "published total": ("series", b"retail.adapter.events.published"),
    "failed total": ("series", b"retail.adapter.events.failed"),
    "first log line": ("logs", b"drill-sample-line-one"),
    "second log line": ("logs", b"drill-sample-line-two"),
    "trace": ("traces", SPAN_NAME.encode()),
}

arrived: set = set()
paths: dict = {}
unreadable: set = set()
collected: dict = {}


class _Buffer(ctypes.Structure):
    _fields_ = [("data", ctypes.c_void_p), ("size", ctypes.c_size_t), ("pos", ctypes.c_size_t)]


def zstd_decompress(body: bytes) -> bytes:
    """The trace intake is zstd, which Python 3.11 cannot read; the image's own libzstd can."""
    library = ctypes.CDLL(ctypes.util.find_library("zstd") or "libzstd.so.1")
    library.ZSTD_createDStream.restype = ctypes.c_void_p
    library.ZSTD_freeDStream.argtypes = [ctypes.c_void_p]
    library.ZSTD_decompressStream.restype = ctypes.c_size_t
    library.ZSTD_decompressStream.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Buffer), ctypes.POINTER(_Buffer)]
    library.ZSTD_isError.argtypes = [ctypes.c_size_t]
    stream = library.ZSTD_createDStream()
    source = ctypes.create_string_buffer(body, len(body))
    target = ctypes.create_string_buffer(1 << 16)
    reading = _Buffer(ctypes.cast(source, ctypes.c_void_p), len(body), 0)
    parts = []
    try:
        while True:
            writing = _Buffer(ctypes.cast(target, ctypes.c_void_p), len(target), 0)
            status = library.ZSTD_decompressStream(stream, ctypes.byref(writing), ctypes.byref(reading))
            if library.ZSTD_isError(status):
                return b""
            parts.append(target.raw[:writing.pos])
            if reading.pos == reading.size and writing.pos < writing.size:
                return b"".join(parts)
    finally:
        library.ZSTD_freeDStream(stream)


def decode(body: bytes, encoding: str) -> bytes:
    if encoding == "gzip":
        return gzip.decompress(body)
    if encoding in ("deflate", "zlib"):
        return zlib.decompress(body)
    if encoding == "zstd":
        return zstd_decompress(body)
    if encoding in ("", "identity"):
        return body
    unreadable.add(encoding)
    return b""


def note_series(body: bytes) -> None:
    """The type and last value under which the Agent sent each adapter metric (the v1 series payload is JSON)."""
    try:
        for series in json.loads(body).get("series", []):
            if series["metric"].startswith("retail.adapter."):
                collected[series["metric"]] = (series.get("type"), series["points"][-1][1])
    except (ValueError, KeyError, IndexError, AttributeError):
        pass


def record(path: str, body: bytes) -> None:
    if path.endswith("/series"):
        note_series(body)
    for name, (part, text) in EXPECTED.items():
        if part in path and text in body:
            arrived.add(name)


class Intake(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            body = b""
            while size := int(self.rfile.readline().strip() or b"0", 16):
                body += self.rfile.read(size)
                self.rfile.readline()
            self.rfile.readline()
        else:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        path = self.path.split("?")[0]
        encoding = (self.headers.get("Content-Encoding") or "").lower()
        paths[path] = encoding or "none"
        record(path, decode(body, encoding))
        self._answer(202, b"{}")

    do_PUT = do_POST

    def do_GET(self):  # noqa: N802
        self._answer(200, b'{"valid": true}')

    def _answer(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *arguments):
        pass


class Adapter(Intake):
    def do_GET(self):  # noqa: N802
        if self.path != "/actuator/prometheus":
            self._answer(404, b"")
            return
        body = (SAMPLES / "metrics.txt").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def sample_trace() -> bytes:
    now = time.time_ns()
    span = {"trace_id": 1234567890, "span_id": 987654321, "parent_id": 0, "name": SPAN_NAME, "resource": SPAN_NAME,
            "service": "pos-adapter", "type": "custom", "start": now, "duration": 1_000_000, "error": 0,
            "metrics": {"_sampling_priority_v1": 2}, "meta": {}}
    return json.dumps([[span]]).encode()


def post_trace() -> bool:
    request = urllib.request.Request(AGENT_TRACES, data=sample_trace(), method="PUT",
                                     headers={"Content-Type": "application/json", "X-Datadog-Trace-Count": "1"})
    try:
        with urllib.request.urlopen(request, timeout=5):
            return True
    except OSError:
        return False


def main() -> int:
    for port, handler in ((ADAPTER_PORT, Adapter), (INTAKE_PORT, Intake)):
        server = ThreadingHTTPServer(("0.0.0.0", port), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    deadline = time.monotonic() + TIMEOUT_S
    posted = False
    while time.monotonic() < deadline and len(arrived) < len(EXPECTED):
        posted = posted or post_trace()
        time.sleep(2)
    for name in EXPECTED:
        print(f"drill: {name}: {'arrived' if name in arrived else 'MISSING'}")
    for metric, (kind, value) in sorted(collected.items()):
        print(f"drill: collected {metric} as {kind}, value {value}")
    print(f"drill: request paths and encodings: {dict(sorted(paths.items()))}")
    if unreadable:
        print(f"drill: encodings the stand-in cannot read: {sorted(unreadable)}")
    print(f"drill: sample trace accepted by the Agent: {posted}")
    return 0 if len(arrived) == len(EXPECTED) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
