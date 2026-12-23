# Databricks notebook source
# MAGIC %md
# MAGIC # F15 smoke test: can this workspace run the managed Vector Search index?
# MAGIC
# MAGIC Run as a **serverless notebook** before any F15 step is used. It checks gates V1 to V5 of
# MAGIC `specs/015-vector-search-catalog/research.md` R8 and prints `PASS` or `FAIL` for each:
# MAGIC
# MAGIC - V1 a scratch Vector Search endpoint provisions
# MAGIC - V2 two scratch documents are indexed and the expected one is the top result
# MAGIC - V3 a repeated query answers in under 1 second
# MAGIC - V4 a scratch source with a row filter, queried **as a non-admin user** (needs `non_admin_user`; see below)
# MAGIC - V5 the embedding endpoint answers `ai_query`
# MAGIC
# MAGIC Every scratch object is prefixed `_smoke_f15` (the endpoint is `smoke-f15`: endpoint names may not start with an
# MAGIC underscore) and is removed in a `finally`. **V4**: with `non_admin_user` set and `keep_v4 = true`, the V4 objects stay;
# MAGIC the non-admin user then runs this notebook with `phase = v4_query`, and the owner runs `phase = cleanup` last.
# MAGIC
# MAGIC **Never run so far.** Record each gate, the client version and the embedding model in
# MAGIC `specs/015-vector-search-catalog/gates.md`. A free-edition workspace may refuse V1; that is a result, not a bug.

# COMMAND ----------

# MAGIC %pip install -q databricks-vectorsearch

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

import time
from importlib.metadata import version

from databricks.vector_search.client import VectorSearchClient

for name, default in [("catalog", "workspace"), ("schema", "retail_demo"), ("vs_endpoint_name", "smoke-f15"),
                      ("embedding_endpoint", "databricks-gte-large-en"), ("non_admin_user", ""), ("keep_v4", "false"),
                      ("phase", "all")]:
    dbutils.widgets.text(name, default)
CATALOG, SCHEMA, ENDPOINT, EMBEDDING, NON_ADMIN, KEEP_V4, PHASE = (dbutils.widgets.get(n) for n in (
    "catalog", "schema", "vs_endpoint_name", "embedding_endpoint", "non_admin_user", "keep_v4", "phase"))



def check_settings(catalog, schema, endpoint, embedding, non_admin, keep_v4, phase):
    """Refuse widget values that could reach SQL as anything but a name, or point the cleanup at a real endpoint."""
    import re

    rules = [("catalog", catalog, r"[A-Za-z0-9_]+"), ("schema", schema, r"[A-Za-z0-9_]+"),
             ("vs_endpoint_name", endpoint, r"smoke-[a-z0-9-]+"), ("embedding_endpoint", embedding, r"[A-Za-z0-9_.-]+"),
             ("non_admin_user", non_admin, r"([A-Za-z0-9_.+@-]+)?"), ("keep_v4", keep_v4, r"true|false"),
             ("phase", phase, r"all|v4_query|cleanup")]
    for label, value, pattern in rules:
        if not re.fullmatch(pattern, value):
            raise ValueError(f"widget {label} has an unacceptable value; allowed pattern: {pattern} (the endpoint must start "
                             "with smoke- so that the cleanup can never delete a real one)")


check_settings(CATALOG, SCHEMA, ENDPOINT, EMBEDDING, NON_ADMIN, KEEP_V4, PHASE)

SOURCE = f"{CATALOG}.{SCHEMA}._smoke_f15_docs"
INDEX = f"{CATALOG}.{SCHEMA}._smoke_f15_index"
V4_SOURCE = f"{CATALOG}.{SCHEMA}._smoke_f15_v4_docs"
V4_INDEX = f"{CATALOG}.{SCHEMA}._smoke_f15_v4_index"
V4_FILTER = f"{CATALOG}.{SCHEMA}._smoke_f15_v4_filter"
RESULTS = {}
V4_READY = False  # the V4 objects were created and are kept for phase=v4_query
ENDPOINT_CREATED = False  # only an endpoint this run created is deleted by this run

client = VectorSearchClient(disable_notice=True)
print("databricks-vectorsearch", version("databricks-vectorsearch"), "| embedding endpoint", EMBEDDING)

# COMMAND ----------


def record(gate: str, check, detail: str = "") -> None:
    """Run ``check`` (it raises or returns a detail text), print and keep PASS or FAIL with the error."""
    try:
        RESULTS[gate] = ("PASS", str(check() or detail))
    except Exception as error:
        RESULTS[gate] = ("FAIL", f"{type(error).__name__}: {error}")
    print(gate, *RESULTS[gate])


def wait_ready(index, timeout: int = 1200):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = index.describe().get("status", {})
        if "FAIL" in str(status.get("detailed_state", "")).upper():
            raise RuntimeError(f"index failed: {status}")
        if status.get("ready"):
            return
        time.sleep(15)
    raise TimeoutError("index not ready in time")


def top_product(index, text: str, user_columns=("product_id",)) -> list:
    answer = index.similarity_search(query_text=text, columns=list(user_columns), num_results=2)
    return [row[0] for row in answer["result"]["data_array"]]


def create_source(table: str, rows: list, filtered: bool = False) -> None:
    spark.sql(f"CREATE OR REPLACE TABLE {table} (product_id STRING, search_text STRING, region STRING) "
              "TBLPROPERTIES (delta.enableChangeDataFeed = true)")
    values = ", ".join(f"('{i}', '{t}', '{r}')" for i, t, r in rows)
    spark.sql(f"INSERT INTO {table} VALUES {values}")
    if filtered:
        owner = spark.sql("SELECT current_user()").first()[0]
        spark.sql(f"CREATE OR REPLACE FUNCTION {V4_FILTER}(region STRING) RETURNS BOOLEAN "
                  f"RETURN region = 'open' OR current_user() = '{owner}'")
        spark.sql(f"ALTER TABLE {table} SET ROW FILTER {V4_FILTER} ON (region)")


def cleanup(include_v4: bool, keep_endpoint: bool = False) -> None:
    steps = [lambda: client.delete_index(endpoint_name=ENDPOINT, index_name=INDEX), lambda: spark.sql(f"DROP TABLE IF EXISTS {SOURCE}")]
    if include_v4:
        steps += [lambda: client.delete_index(endpoint_name=ENDPOINT, index_name=V4_INDEX),
                  lambda: spark.sql(f"ALTER TABLE {V4_SOURCE} DROP ROW FILTER"),
                  lambda: spark.sql(f"DROP TABLE IF EXISTS {V4_SOURCE}"),
                  lambda: spark.sql(f"DROP FUNCTION IF EXISTS {V4_FILTER}")]
    # The kept V4 index lives on the endpoint. A later phase=cleanup run deletes it by its smoke- name (enforced above)
    if not keep_endpoint and (ENDPOINT_CREATED or PHASE == "cleanup"):
        steps.append(lambda: client.delete_endpoint(ENDPOINT))
    for step in steps:
        try:
            step()
        except Exception as error:  # a scratch object that does not exist is fine; anything else is printed
            print("cleanup:", type(error).__name__, str(error)[:200])


# COMMAND ----------

if PHASE == "v4_query":
    # Run by the non-admin user: the filtered row must not come back (the owner's index copy holds it)
    def v4_query():
        index = client.get_index(endpoint_name=ENDPOINT, index_name=V4_INDEX)
        hidden = top_product(index, "secret documents about frozen fish")
        assert "H1" not in hidden, f"the hidden row H1 was returned to {spark.sql('SELECT current_user()').first()[0]}: {hidden}"
        return f"rows seen: {hidden}"

    record("V4", v4_query)
    dbutils.notebook.exit(f"V4 {RESULTS['V4'][0]}")
if PHASE == "cleanup":
    cleanup(include_v4=True)
    dbutils.notebook.exit("cleaned")
assert PHASE == "all", "phase must be all, v4_query or cleanup"

# COMMAND ----------

try:
    # V5 first: it needs no endpoint and tells the fallback's fate even when V1 fails
    def v5():
        row = spark.sql(f"SELECT ai_query('{EMBEDDING}', 'leche entera', returnType => 'ARRAY<FLOAT>') AS v").first()
        assert row["v"] and len(row["v"]) > 0, "empty embedding"
        return f"{len(row['v'])} dimensions"

    record("V5", v5)

    def v1():
        global ENDPOINT_CREATED
        if ENDPOINT in {e["name"] for e in client.list_endpoints().get("endpoints", [])}:
            raise RuntimeError(f"endpoint {ENDPOINT} already exists: this notebook only creates and deletes its own; "
                               "pick another smoke- name or delete it by hand")
        ENDPOINT_CREATED = True  # from here on the cleanup may delete it, also if the creation stops half way
        client.create_endpoint_and_wait(name=ENDPOINT, endpoint_type="STANDARD")
        return "endpoint online"

    record("V1", v1)

    if RESULTS["V1"][0] == "PASS":
        def v2():
            create_source(SOURCE, [("A", "Whole Milk 1L Dairy", "open"), ("B", "Laundry Detergent 3L Household", "open")])
            index = client.create_delta_sync_index(
                endpoint_name=ENDPOINT, index_name=INDEX, source_table_name=SOURCE, primary_key="product_id",
                pipeline_type="TRIGGERED", embedding_source_column="search_text", embedding_model_endpoint_name=EMBEDDING)
            wait_ready(index)
            top = top_product(index, "something to drink for breakfast, dairy")
            assert top and top[0] == "A", f"expected A first, got {top}"
            return f"top results {top}"

        record("V2", v2)
        if RESULTS["V2"][0] == "PASS":
            def v3():
                index = client.get_index(endpoint_name=ENDPOINT, index_name=INDEX)
                top_product(index, "milk")  # warm
                started = time.monotonic()
                top_product(index, "milk")
                seconds = time.monotonic() - started
                assert seconds < 1.0, f"repeat query took {seconds:.2f} s"
                return f"{seconds:.2f} s"

            record("V3", v3)

            if NON_ADMIN and KEEP_V4 != "true":
                # The query runs as the other user in a second phase, which needs the objects to survive this run
                RESULTS["V4"] = ("NOT RUN", "non_admin_user needs keep_v4=true: the query runs in phase=v4_query")
                print("V4", *RESULTS["V4"])
            elif NON_ADMIN:
                def v4_setup():
                    create_source(V4_SOURCE, [("V1", "open documents about dairy", "open"),
                                              ("H1", "secret documents about frozen fish", "hidden")], filtered=True)
                    index = client.create_delta_sync_index(
                        endpoint_name=ENDPOINT, index_name=V4_INDEX, source_table_name=V4_SOURCE, primary_key="product_id",
                        pipeline_type="TRIGGERED", embedding_source_column="search_text", embedding_model_endpoint_name=EMBEDDING)
                    wait_ready(index)
                    spark.sql(f"GRANT USE CATALOG ON CATALOG {CATALOG} TO `{NON_ADMIN}`")
                    spark.sql(f"GRANT USE SCHEMA ON SCHEMA {CATALOG}.{SCHEMA} TO `{NON_ADMIN}`")
                    spark.sql(f"GRANT SELECT ON TABLE {V4_INDEX} TO `{NON_ADMIN}`")
                    return f"V4 objects ready: run phase=v4_query as {NON_ADMIN}"

                record("V4", v4_setup)
                V4_READY = RESULTS["V4"][0] == "PASS"
                if V4_READY:  # nothing was queried as the other user yet: the gate is open, not passed
                    RESULTS["V4"] = ("NOT RUN", RESULTS["V4"][1])
                    print("V4 setup only: NOT RUN until phase=v4_query has run as the non-admin user")
            else:
                RESULTS["V4"] = ("NOT RUN", "no non_admin_user was given")
                print("V4", *RESULTS["V4"])
        else:
            RESULTS["V3"] = RESULTS["V4"] = ("NOT RUN", "V2 did not pass")
    else:
        RESULTS["V2"] = RESULTS["V3"] = RESULTS["V4"] = ("NOT RUN", "V1 did not pass")
finally:
    keep = V4_READY
    cleanup(include_v4=not keep, keep_endpoint=keep)

# COMMAND ----------

print(f"client databricks-vectorsearch {version('databricks-vectorsearch')}, embedding endpoint {EMBEDDING}")
for gate in ("V1", "V2", "V3", "V4", "V5"):
    print(gate, *RESULTS.get(gate, ("NOT RUN", "")))
if V4_READY:
    print(f"V4 objects were kept: run this notebook as {NON_ADMIN} with phase=v4_query, then as the owner with phase=cleanup")
