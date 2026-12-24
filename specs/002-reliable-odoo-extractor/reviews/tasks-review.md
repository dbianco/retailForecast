# Review — tasks — 2026-12-23

verdict: PASS

## Summary
tasks.md covers every scope item, acceptance criterion and security note of F2, follows the plan, research, data model and contracts, and closes all six plan-review warnings; four non-blocking warnings remain about test mechanics and small differences from the plan's file list.

## Findings
- category: coverage
  severity: warn
  detail: The F2 acceptance criterion says "A run interrupted after extracting but before uploading re-extracts the same records next time". T012 (`upload_fails`) proves this for an upload exception. The only real interruption test is T039 ("`KeyboardInterrupt` raised by the fake uploader: `result="interrupted"`, and the exception is re-raised"), and it checks only the log summary. Add to T039 (or T012) a check that after the `KeyboardInterrupt` the interrupted model's watermark in the state file is unchanged, and that the next run sends the old watermark in its domain. Then the "interrupted" wording of the criterion is tested directly and not only through the upload-error case.
- category: gaps
  severity: warn
  detail: T041 says `configure_logging()` "attaches one `StreamHandler(sys.stderr)` ... does nothing if it is already attached" and is called from `main`. T037, T039 and T046 read the log lines from stderr with `capsys`. pytest's `capsys` gives each test a new `sys.stderr`, but a `StreamHandler` keeps the stream object it was created with. After the first test, the handler would write to an old stream, and later `capsys` assertions would see empty output. T008 or T041 should say how to avoid this. Options: the conftest removes the `odoo` handler after each test; `configure_logging` points an existing handler at the current `sys.stderr` (`handler.setStream(sys.stderr)`); or the handler looks up `sys.stderr` each time it writes.
- category: coherence
  severity: warn
  detail: T047 creates a new file, `tests/odoo/test_isolation.py`. plan.md "Project Structure" lists five test files and no `test_isolation.py` ("adds 5 test files"). research.md R13 lists the same unique file names. quickstart.md §2 row US4-6 places the isolation check in "`tests/odoo/conftest.py` (autouse)". The extra file causes no harm (its name is unique, so R13's rule holds), but the plan and quickstart do not list it. Either mention it in quickstart.md §2 as part of T055, or fold the checks into an existing test file.
- category: gaps
  severity: warn
  detail: The steps in T047 can be read two ways. It says to write a `.env` "at the path the unpatched `ENV_FILE` would point to". That path is the real `odoo/.env`. In the same sentence it says to use `tmp_path` and to "swap `ENV_FILE` back only inside this test, never touching the real `odoo/.env`". If the test points `ENV_FILE` at a tmp `.env`, it no longer shows that "the autouse fixture prevents it from being read". If it does not, it has to write to `odoo/.env`. State the intended check precisely. One option is two asserts. (a) Under the autouse fixture, `odoo_client.ENV_FILE` is under `tmp_path` and does not exist, and the client uses the conftest key. (b) Point `ENV_FILE` at a `tmp_path/.env` that holds the decoy key and delete `ODOO_API_KEY` from the environment: the client then reads the decoy. Assert (b) shows that the loader really reads `ENV_FILE`, so (a) proves the redirection works.

## Checklist
- Coverage of F2 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
