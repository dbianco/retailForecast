# Databricks notebook source
# MAGIC %md
# MAGIC # F14 smoke test: publish, look up and serve on scratch objects
# MAGIC
# MAGIC Run as a **serverless notebook** from a Git folder or a deployed copy of the repository (it imports `../src`), as a
# MAGIC member of `retail-hq`, **before** any F14 step is used. It checks gates S1 to S9 of
# MAGIC `specs/014-model-serving-feature-store/research.md` R11 and prints `PASS` or `FAIL` for each.
# MAGIC
# MAGIC Needs: the Lakebase project (created once by hand), the two service principals (the publisher in `retail-hq`, the
# MAGIC scoring one in no `retail-*` group), UC schema `feature_store` and the publisher's Postgres role
# MAGIC (`scripts/f14_setup.py --phase pre`) and the function `retail_can_see_region` (main bundle).
# MAGIC
# MAGIC Every object is named `f14_smoke_*` and is deleted at the end; the project is never touched. The checks that need
# MAGIC another identity run this same notebook in a scratch job with `run_as` that principal (widget `mode`).
# MAGIC
# MAGIC **Never run so far.** Record each gate in `specs/014-model-serving-feature-store/gates.md`.

# COMMAND ----------

# MAGIC %pip install -q "databricks-feature-engineering>=0.13.0" "mlflow>=3.1,<4" "scikit-learn==1.6.1" "psycopg[binary]==3.3.10" "databricks-sdk>=0.178"

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

import json
import sys
import time
from datetime import timedelta
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path.cwd().parent / "src"))

from databricks.sdk import WorkspaceClient

from serving_lib import RefreshError, read_until_published, trigger_serving_refresh

for name, default in [("catalog", "workspace"), ("schema", "retail_demo"), ("lakebase_project", "retail-demo"),
                      ("publisher_service_principal", ""), ("scoring_service_principal", ""), ("mode", "main"),
                      ("cold_wait_minutes", "35")]:
    dbutils.widgets.text(name, default)
CATALOG, SCHEMA, PROJECT, PUBLISHER, SCORING, MODE = (dbutils.widgets.get(n) for n in (
    "catalog", "schema", "lakebase_project", "publisher_service_principal", "scoring_service_principal", "mode"))

TABLE = f"{CATALOG}.{SCHEMA}.f14_smoke_features"
ONLINE_TABLE = f"{CATALOG}.feature_store.f14_smoke_features"
PUBLISHER_TABLE = f"{CATALOG}.{SCHEMA}.f14_smoke_publisher"
PUBLISHER_ONLINE = f"{CATALOG}.feature_store.f14_smoke_publisher"
MODEL = f"{CATALOG}.{SCHEMA}.f14_smoke_model"
ENDPOINT = "f14_smoke_endpoint"
ROLE = "f14_smoke"
ROWS = [{"k": "k1", "d": "2026-01-01", "value": 1.0}, {"k": "k1", "d": "2026-01-02", "value": 2.0}]

workspace = WorkspaceClient()

# COMMAND ----------


def online_query(sql: str):
    import psycopg

    endpoint = workspace.postgres.get_endpoint(f"projects/{PROJECT}/branches/production/endpoints/primary")
    token = workspace.postgres.generate_database_credential(endpoint=endpoint.name).token
    with psycopg.connect(host=endpoint.status.hosts.host, dbname=CATALOG, user=workspace.current_user.me().user_name,
                         password=token, sslmode="require", connect_timeout=30) as connection:
        return connection.execute(sql).fetchall()


def publish(source: str, online: str):
    from databricks.feature_engineering import FeatureEngineeringClient

    fe = FeatureEngineeringClient()
    store = fe.get_online_store(name=PROJECT)
    assert store is not None, f"Lakebase project {PROJECT} not found"
    return fe.publish_table(online_store=store, source_table_name=source, online_table_name=online, publish_mode="SNAPSHOT")


def wait_for_rows(count: int):
    def read():
        return {"row_count": online_query("SELECT count(*) FROM feature_store.f14_smoke_features")[0][0]}

    return read_until_published(read, {"row_count": count}, timeout=1200)


def invoke(k: str, d: str):
    """(seconds, predictions) of one call; raises with the platform's status and text when the endpoint refuses it."""
    started = time.monotonic()
    answer = workspace.serving_endpoints.query(ENDPOINT, dataframe_records=[{"k": k, "d": d}])
    return time.monotonic() - started, answer.predictions


def refused(k: str, d: str) -> str:
    try:
        _, predictions = invoke(k, d)
    except Exception as error:
        text = f"{type(error).__name__}: {error}"
        # Only the model's own refusal counts: a call that fails for another reason (no endpoint because S8 failed,
        # authentication, network) must not pass the gate.
        if "no features" not in text and "INVALID_PARAMETER_VALUE" not in text:
            raise AssertionError(f"the endpoint failed for another reason than the model's refusal: {text}") from error
        return text
    raise AssertionError(f"a key with no row was answered with {predictions}")


# Modes of the scratch jobs: the code below them runs only in the notebook the person started
if MODE == "connect":  # run_as the publisher
    assert spark.sql("SELECT is_account_group_member('retail-hq')").first()[0], "the publisher is not in retail-hq"
    publish(PUBLISHER_TABLE, PUBLISHER_ONLINE)
    read_until_published(
        lambda: {"row_count": online_query("SELECT count(*) FROM feature_store.f14_smoke_publisher")[0][0]},
        {"row_count": len(ROWS)}, timeout=1200)
    dbutils.notebook.exit("connected")
if MODE == "invoke":  # run_as the scoring principal, which reads no offline row
    assert spark.sql(f"SELECT count(*) FROM {TABLE}").first()[0] == 0, "the scoring principal reads offline rows"
    print(invoke(ROWS[0]["k"], ROWS[0]["d"]))
    dbutils.notebook.exit("invoked")
if MODE == "noop":
    dbutils.notebook.exit("ok")
if MODE == "fail":
    raise RuntimeError("scratch failure, expected by gate S9")
if MODE == "trigger":
    trigger_serving_refresh(workspace.jobs, role=ROLE)
    dbutils.notebook.exit("triggered")

# COMMAND ----------

if not PUBLISHER or not SCORING:
    raise ValueError("set the widgets publisher_service_principal and scoring_service_principal (application ids)")

NOTEBOOK = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
RESULTS, JOBS = {}, []


def gate(name: str, check):
    try:
        detail = check()
        RESULTS[name] = f"PASS {detail or ''}".strip()
    except Exception as error:
        RESULTS[name] = f"FAIL {type(error).__name__}: {error}"
    print(f"{name} {RESULTS[name]}")


def scratch_job(mode: str, run_as=None, tags=None, **parameters) -> int:
    from databricks.sdk.service.jobs import JobRunAs, NotebookTask, Task

    values = {"mode": mode, "catalog": CATALOG, "schema": SCHEMA, "lakebase_project": PROJECT, **parameters}
    created = workspace.jobs.create(
        name=f"f14_smoke_{mode}", tags=tags, run_as=JobRunAs(service_principal_name=run_as) if run_as else None,
        tasks=[Task(task_key=mode, notebook_task=NotebookTask(notebook_path=NOTEBOOK, base_parameters=values))])
    JOBS.append(created.job_id)
    return created.job_id


def run_job(job_id: int) -> str:
    run = workspace.jobs.run_now(job_id=job_id).result(timeout=timedelta(minutes=30))
    result = run.state.result_state.value
    if result != "SUCCESS":
        raise RuntimeError(f"{result}: {run.state.state_message} {run.run_page_url}")
    return run.run_page_url


def create_table(name: str):
    spark.sql(f"CREATE OR REPLACE TABLE {name} (k STRING NOT NULL, d STRING NOT NULL, value DOUBLE, category STRING, "
              f"region STRING, CONSTRAINT {name.split('.')[-1]}_pk PRIMARY KEY (k, d))")
    values = ", ".join(f"('{r['k']}', '{r['d']}', {r['value']}, 'x', 'Centro')" for r in ROWS)
    spark.sql(f"INSERT INTO {name} VALUES {values}")


def s1():
    create_table(TABLE)
    spark.sql(f"ALTER TABLE {TABLE} SET ROW FILTER {CATALOG}.{SCHEMA}.retail_can_see_region ON (region)")
    publish(TABLE, ONLINE_TABLE)
    return wait_for_rows(len(ROWS))


def s2():
    time.sleep(600)  # idle, so that a scale-to-zero project has a chance to suspend
    rows = online_query("SELECT k, d, value FROM feature_store.f14_smoke_features ORDER BY d")
    assert len(rows) == len(ROWS), f"expected {len(ROWS)} online rows after 10 idle minutes, got {rows}"
    # The gate asks for the endpoint's own lookup, not only a direct connection: call it after the idle time
    _, predictions = invoke(ROWS[0]["k"], ROWS[0]["d"])
    assert json.dumps(predictions).count(str(ROWS[0]["value"])) >= 1, f"{ROWS[0]} got {predictions} after the idle time"
    return f"{rows}; the endpoint answered {predictions}"


def s8():
    import mlflow
    from databricks.feature_engineering import FeatureEngineeringClient, FeatureLookup
    from databricks.sdk.service.serving import EndpointCoreConfigInput, ServedEntityInput
    from mlflow.types import ColSpec, Schema

    class Echo(mlflow.pyfunc.PythonModel):
        def predict(self, context, model_input, params=None):
            from mlflow.exceptions import MlflowException
            from mlflow.protos.databricks_pb2 import INVALID_PARAMETER_VALUE

            if model_input["category"].isna().any():
                raise MlflowException("no features for k, d", error_code=INVALID_PARAMETER_VALUE)
            return model_input[["value"]].astype(float)

    fe = FeatureEngineeringClient()
    mlflow.set_registry_uri("databricks-uc")
    mlflow.set_experiment(f"/Users/{workspace.current_user.me().user_name}/f14_smoke")
    labels = spark.createDataFrame([(ROWS[0]["k"], ROWS[0]["d"], 0.0)], "k STRING, d STRING, label DOUBLE")
    training_set = fe.create_training_set(
        df=labels, label="label",
        feature_lookups=[FeatureLookup(table_name=TABLE, lookup_key=["k", "d"], feature_names=["value", "category"])])
    with mlflow.start_run(run_name="f14_smoke"):
        info = fe.log_model(model=Echo(), artifact_path="f14_smoke", flavor=mlflow.pyfunc, training_set=training_set,
                            registered_model_name=MODEL, output_schema=Schema([ColSpec("double", "value")]))
    entity = ServedEntityInput(entity_name=MODEL, entity_version=str(info.registered_model_version),
                               workload_size="Small", scale_to_zero_enabled=True)
    workspace.serving_endpoints.create(ENDPOINT, config=EndpointCoreConfigInput(name=ENDPOINT, served_entities=[entity])
                                       ).result(timeout=timedelta(minutes=30))
    return f"model version {info.registered_model_version}, endpoint ready"


def s4():
    from databricks.sdk.service.serving import ServingEndpointAccessControlRequest, ServingEndpointPermissionLevel

    time.sleep(60 * int(dbutils.widgets.get("cold_wait_minutes")))  # until the endpoint has scaled to zero
    timings = []
    for row in ROWS:
        seconds, predictions = invoke(row["k"], row["d"])
        assert json.dumps(predictions).count(str(row["value"])) >= 1, f"{row} got {predictions}"
        timings.append(round(seconds, 2))
    endpoint = workspace.serving_endpoints.get(ENDPOINT)
    workspace.serving_endpoints.set_permissions(endpoint.id, access_control_list=[ServingEndpointAccessControlRequest(
        service_principal_name=SCORING, permission_level=ServingEndpointPermissionLevel.CAN_QUERY)])
    spark.sql(f"GRANT SELECT ON TABLE {TABLE} TO `{SCORING}`")
    run_job(scratch_job("invoke", run_as=SCORING))
    assert timings[0] < 10, f"cold call took {timings[0]} s"
    return f"seconds (first is the cold one): {timings}; the scoring principal was answered"


def s5():
    return refused(ROWS[0]["k"], "2026-01-09")


def s3():
    spark.sql(f"DELETE FROM {TABLE} WHERE d = '{ROWS[1]['d']}'")
    publish(TABLE, ONLINE_TABLE)
    return wait_for_rows(1)


def stopped_state(pipeline_id: str) -> str:
    """State of the pipeline's latest update once it has ended: COMPLETED when the snapshot finished, CANCELED or FAILED
    when it was cut short."""
    for _ in range(30):
        updates = workspace.pipelines.get(pipeline_id).latest_updates or []
        state = getattr(updates[0].state, "value", updates[0].state) if updates else None
        if state in ("COMPLETED", "CANCELED", "FAILED"):
            return state
        time.sleep(10)
    raise AssertionError("the publish pipeline did not end within 5 minutes of the stop request")


def s7():
    before = online_query("SELECT k, d, value FROM feature_store.f14_smoke_features ORDER BY k, d")
    spark.sql(f"INSERT INTO {TABLE} VALUES ('k2', '2026-01-01', 3.0, 'x', 'Centro')")
    published = publish(TABLE, ONLINE_TABLE)
    workspace.pipelines.stop(published.pipeline_id)  # interrupt the snapshot
    state = stopped_state(published.pipeline_id)
    if state == "COMPLETED":
        raise AssertionError("INCONCLUSIVE: the publish finished before it could be interrupted, so partial-failure "
                             "safety was not exercised; do not rely on it (research R2, gate S7) or retry with more rows")
    rows = online_query("SELECT k, d, value FROM feature_store.f14_smoke_features ORDER BY k, d")
    assert rows, "the online copy is empty after the interrupted publish"
    gone = [row for row in before if row not in rows]
    assert not gone, (f"rows that were online before the interrupted publish are gone: {gone}; "
                      "do not rely on partial-failure safety (research R2, gate S7)")
    return f"the publish ended {state}; online rows after the interruption: {rows}; every row from before survived"


def s6():
    create_table(PUBLISHER_TABLE)
    spark.sql(f"GRANT SELECT ON TABLE {PUBLISHER_TABLE} TO `{PUBLISHER}`")
    url = run_job(scratch_job("connect", run_as=PUBLISHER))
    public = online_query("SELECT has_schema_privilege('public', 'feature_store', 'USAGE')")[0][0]
    assert not public, "every Postgres role (F9's too) can use schema feature_store"
    return f"publisher published and read its scratch table ({url}); PUBLIC has no access to feature_store"


def s9():
    caller = scratch_job("trigger")
    absent = run_job(caller)  # no tagged job yet: succeeds without starting anything
    target = scratch_job("noop", tags={"retail_role": ROLE})
    run_job(caller)
    assert list(workspace.jobs.list_runs(job_id=target)), "the tagged job was not started"
    workspace.jobs.delete(target)
    JOBS.remove(target)
    scratch_job("fail", tags={"retail_role": ROLE})
    try:
        run_job(caller)
    except (RuntimeError, RefreshError):
        return f"absent job succeeded ({absent}); found job started and awaited; its failure failed the caller"
    raise AssertionError("the caller succeeded although the tagged job fails")


def cleanup():
    import mlflow

    client = mlflow.MlflowClient(registry_uri="databricks-uc")
    steps = [("endpoint", lambda: workspace.serving_endpoints.delete(ENDPOINT))]
    steps += [(f"job {j}", lambda j=j: workspace.jobs.delete(j)) for j in JOBS]
    steps += [("model", lambda: client.delete_registered_model(MODEL))]
    steps += [(f"online {t}", lambda t=t: workspace.feature_store.delete_online_table(t))
              for t in (ONLINE_TABLE, PUBLISHER_ONLINE)]
    steps += [(f"table {t}", lambda t=t: spark.sql(f"DROP TABLE IF EXISTS {t}")) for t in (TABLE, PUBLISHER_TABLE)]
    for label, step in steps:
        try:
            step()
            print(f"deleted {label}")
        except Exception as error:  # an object a failed gate never created is expected here; check the list by hand
            print(f"not deleted {label}: {type(error).__name__}: {error}")


# COMMAND ----------

try:
    for name, check in [("S1", s1), ("S8", s8), ("S4", s4), ("S2", s2), ("S5", s5), ("S3", s3), ("S7", s7), ("S6", s6),
                        ("S9", s9)]:
        gate(name, check)
finally:
    cleanup()

print(json.dumps(dict(sorted(RESULTS.items())), indent=2))
print("client version to pin:", version("databricks-feature-engineering"))
