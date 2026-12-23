# Databricks notebook source
# MAGIC %md
# MAGIC # 08b - Publish the features online and serve the forecast
# MAGIC
# MAGIC Two steps, each a task of the `serving/` bundle (widget `step`):
# MAGIC
# MAGIC - `publish` (as the publishing service principal): copies `pos_forecast_features` into the shared Lakebase project,
# MAGIC   reads the online copy back and records what it saw in `feature_publish_log`.
# MAGIC - `deploy` (as the identity that runs `retail_daily`): packages the three `@champion` models with a feature lookup as
# MAGIC   `demand_forecast_serving` and points the endpoint `retail-demand-forecast` at it when something changed.
# MAGIC
# MAGIC A request carries three fields; the server looks the features up. **Request-to-lookup mapping** (exact match):
# MAGIC
# MAGIC | Request field | Table key |
# MAGIC | --- | --- |
# MAGIC | `store_id` | `store_id` |
# MAGIC | `product_id` | `product_id` |
# MAGIC | `sale_date` | `feature_date` |
# MAGIC
# MAGIC **Not run in a workspace yet:** `specs/014-model-serving-feature-store/gates.md`.

# COMMAND ----------

# MAGIC %pip install -q "databricks-feature-engineering>=0.13.0" "mlflow>=3.1,<4" "scikit-learn==1.6.1" "psycopg[binary]==3.3.10" "databricks-sdk>=0.178"

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

from datetime import timedelta
from pathlib import Path

from databricks.feature_engineering import FeatureEngineeringClient, FeatureLookup
from databricks.sdk import WorkspaceClient

from serving_lib import (
    CODE_FILES,
    LABEL,
    LOOKUP_FEATURES,
    LOOKUP_KEY,
    access_plan,
    check_deploy_identity,
    check_visible_rows,
    code_hash,
    deploy_action,
    label_frame,
    probe_lookup,
    read_back_and_close,
    read_until_published,
    served_version,
    update_state,
    verify_served,
    wait_while_updating,
)

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "retail_demo")
dbutils.widgets.dropdown("step", "publish", ["publish", "deploy"])
dbutils.widgets.text("lakebase_project", "retail-demo")
dbutils.widgets.text("scoring_service_principal", "")
dbutils.widgets.text("force", "false")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
STEP = dbutils.widgets.get("step")
PROJECT = dbutils.widgets.get("lakebase_project")


def fq(table: str) -> str:
    return f"{CATALOG}.{SCHEMA}.{table}"


TABLE = fq("pos_forecast_features")
# The online table's catalog names its Postgres database, so this is database <catalog>, schema feature_store
ONLINE_SCHEMA, ONLINE_NAME = "feature_store", "pos_forecast_features"
ONLINE_TABLE = f"{CATALOG}.{ONLINE_SCHEMA}.{ONLINE_NAME}"
MODEL_NAME = fq("demand_forecast_serving")
CHAMPIONS = {"point_version": fq("demand_forecast"), "p10_version": fq("demand_forecast_p10"),
             "p90_version": fq("demand_forecast_p90")}
ENDPOINT = "retail-demand-forecast"
WINDOW_SQL = ("SELECT count(*) AS row_count, min(feature_date) AS first_feature_date, max(feature_date) AS last_feature_date, "
              "min(last_sales_date) AS last_sales_date, "
              "CASE WHEN count(DISTINCT build_id) = 1 THEN min(build_id) END AS build_id FROM {table}")

workspace = WorkspaceClient()
fe = FeatureEngineeringClient()

# COMMAND ----------

# MAGIC %md ## Publish

# COMMAND ----------


def online_connection():
    """Postgres connection to the shared project as the running identity, with a short-lived token as the password."""
    import psycopg

    endpoint = workspace.postgres.get_endpoint(f"projects/{PROJECT}/branches/production/endpoints/primary")
    token = workspace.postgres.generate_database_credential(endpoint=endpoint.name).token
    return psycopg.connect(host=endpoint.status.hosts.host, dbname=CATALOG, user=workspace.current_user.me().user_name,
                           password=token, sslmode="require", connect_timeout=30)


def close_public(strict: bool) -> None:
    """Revokes PUBLIC's access to the Postgres schema and looks at what is left. It is called every time the readback polls,
    so the schema is closed within one interval of the publish creating it (it cannot be revoked before: on the first run it
    does not exist yet), and once more at the end, whether or not the readback succeeded. ``strict`` raises on a failure; the
    polling calls do not, because the schema may not exist yet."""
    try:
        with online_connection() as connection:
            connection.execute(f"REVOKE ALL ON SCHEMA {ONLINE_SCHEMA} FROM PUBLIC")
            # A revoke by a role that does not own the schema only warns, so look at what is left
            query = f"SELECT has_schema_privilege('public', '{ONLINE_SCHEMA}', 'USAGE')"
            if connection.execute(query).fetchone()[0]:
                raise RuntimeError(f"PUBLIC can still use Postgres schema {ONLINE_SCHEMA}")
    except Exception:
        if strict:
            raise


def read_online() -> dict:
    close_public(strict=False)
    with online_connection() as connection, connection.cursor() as cursor:
        cursor.execute(WINDOW_SQL.format(table=f"{ONLINE_SCHEMA}.{ONLINE_NAME}"))
        return dict(zip([column.name for column in cursor.description], cursor.fetchone()))


def publish() -> None:
    store = fe.get_online_store(name=PROJECT)
    if store is None:
        raise RuntimeError(f"Lakebase project {PROJECT} not found: it is created once by hand (README)")
    expected = spark.sql(WINDOW_SQL.format(table=TABLE)).first().asDict()
    newest = spark.sql(f"SELECT build_id, row_count FROM {fq('feature_build_log')} ORDER BY built_at DESC LIMIT 1").first()
    if newest is None or newest["build_id"] != expected["build_id"]:
        raise RuntimeError(f"{TABLE} holds build {expected['build_id']}, not the newest of the build log: run 08 first")
    check_visible_rows(expected["row_count"], newest["row_count"])

    fe.publish_table(online_store=store, source_table_name=TABLE, online_table_name=ONLINE_TABLE, publish_mode="SNAPSHOT")
    observed = read_back_and_close(lambda: read_until_published(read_online, expected, timeout=900),
                                   lambda: close_public(strict=True))

    spark.sql(f"INSERT INTO {fq('feature_publish_log')} VALUES (:build_id, :last_sales_date, :first_feature_date, "
              ":last_feature_date, :row_count, current_timestamp())", args=observed)
    print(f"published {observed}")


# COMMAND ----------

# MAGIC %md ## Deploy

# COMMAND ----------


def served_model(models, first_date: str, last_date: str):
    """The pyfunc around ``serving_lib.score``; a request without a forecast is the caller's error (HTTP 400)."""
    import mlflow
    from mlflow.exceptions import MlflowException
    from mlflow.protos.databricks_pb2 import INVALID_PARAMETER_VALUE

    class DemandForecast(mlflow.pyfunc.PythonModel):
        def predict(self, context, model_input, params=None):
            from serving_lib import RequestError, score

            try:
                return score(model_input, *models, first_date=first_date, last_date=last_date)
            except RequestError as error:
                raise MlflowException(str(error), error_code=INVALID_PARAMETER_VALUE) from error

    return DemandForecast()


def log_served_model(tags: dict) -> str:
    """Log and register a new version of the served model; the lookup travels with it, so the caller sends no features."""
    import cloudpickle
    import mlflow
    import numpy
    import pandas
    import sklearn
    from mlflow.types import ColSpec, Schema

    models = [mlflow.sklearn.load_model(f"models:/{name}/{tags[tag]}") for tag, name in CHAMPIONS.items()]
    keys = spark.table(TABLE).select("store_id", "product_id", "feature_date").toPandas()
    training_set = fe.create_training_set(
        df=spark.createDataFrame(label_frame(keys)),
        feature_lookups=[FeatureLookup(table_name=TABLE, lookup_key=LOOKUP_KEY, feature_names=LOOKUP_FEATURES)],
        label=LABEL,
    )
    # The versions of this run, which are those the champions were trained and pickled with
    requirements = [f"{module.__name__.replace('sklearn', 'scikit-learn')}=={module.__version__}"
                    for module in (mlflow, sklearn, numpy, pandas, cloudpickle)]
    mlflow.set_experiment(f"/Users/{workspace.current_user.me().user_name}/retail-demand-forecast")
    with mlflow.start_run(run_name="serving-model"):
        info = fe.log_model(
            model=served_model(models, tags["first_date"], tags["last_date"]),
            artifact_path="demand_forecast_serving",
            flavor=mlflow.pyfunc,
            training_set=training_set,
            registered_model_name=MODEL_NAME,
            # The client builds the signature from the training set; only the response has to be declared
            output_schema=Schema([ColSpec("double", name) for name in ("forecast_units", "p10", "p90")]),
            code_paths=[str(Path.cwd() / name) for name in CODE_FILES],
            pip_requirements=requirements,
        )
    version = str(info.registered_model_version)
    for name, value in tags.items():
        mlflow.MlflowClient().set_model_version_tag(MODEL_NAME, version, name, value)
    return version


def current_endpoint(timeout=timedelta(minutes=10)):
    """The endpoint, or None. Waits only while an update is running: a failed or cancelled one is returned so that
    ``deploy_action`` can repair it (the SDK waiter ``wait_get_serving_endpoint_not_updating`` raises on those states)."""
    from databricks.sdk.errors import NotFound

    def get():
        try:
            return workspace.serving_endpoints.get(ENDPOINT)
        except NotFound:
            return None

    return wait_while_updating(get, timeout.total_seconds())


def point_endpoint_at(version: str, exists: bool) -> None:
    from databricks.sdk.service.serving import EndpointCoreConfigInput, ServedEntityInput

    entity = ServedEntityInput(entity_name=MODEL_NAME, entity_version=version, workload_size="Small",
                               scale_to_zero_enabled=True)
    if exists:
        waiter = workspace.serving_endpoints.update_config(ENDPOINT, served_entities=[entity])
    else:
        waiter = workspace.serving_endpoints.create(
            ENDPOINT, config=EndpointCoreConfigInput(name=ENDPOINT, served_entities=[entity]))
    waiter.result(timeout=timedelta(minutes=20))


def set_access(endpoint_id: str, plan: dict) -> None:
    """Applies ``serving_lib.access_plan``: invoke rights for retail-hq and the scoring principal only, and the latter may
    also read the feature table."""
    from databricks.sdk.service.serving import ServingEndpointAccessControlRequest, ServingEndpointPermissionLevel

    workspace.serving_endpoints.set_permissions(endpoint_id, access_control_list=[
        ServingEndpointAccessControlRequest(
            group_name=entry.get("group_name"), service_principal_name=entry.get("service_principal_name"),
            permission_level=ServingEndpointPermissionLevel(entry["permission_level"]))
        for entry in plan["endpoint"]])
    spark.sql(plan["sql"])


def deploy() -> None:
    import mlflow

    check_deploy_identity(workspace.current_user.me().user_name, workspace.tables.get(TABLE).owner)
    plan = access_plan(dbutils.widgets.get("scoring_service_principal"), TABLE)  # refuses a bad principal before any work
    force = dbutils.widgets.get("force").strip().lower() == "true"
    published = spark.sql(f"SELECT * FROM {fq('feature_publish_log')} ORDER BY published_at DESC LIMIT 1").first()
    if published is None:
        raise RuntimeError("nothing has been published yet: run the publish step first")

    mlflow.set_registry_uri("databricks-uc")
    client = mlflow.MlflowClient()
    tags = {tag: str(client.get_model_version_by_alias(name, "champion").version) for tag, name in CHAMPIONS.items()}
    tags |= {"first_date": published["first_feature_date"], "last_date": published["last_feature_date"],
             "code_hash": code_hash(Path.cwd())}

    endpoint = current_endpoint()
    version = served_version(endpoint, MODEL_NAME)
    served_tags = client.get_model_version(MODEL_NAME, version).tags if version else None
    action = deploy_action(tags, served_tags, update_state(endpoint), force)
    if action == "update":
        version = log_served_model(tags)
        point_endpoint_at(version, exists=endpoint is not None)
        endpoint = current_endpoint()
    verify_served(endpoint, MODEL_NAME, version)
    # Ready is not enough: a recreated online table loses the endpoint's SELECT grant and lookups fail silently
    sample = spark.sql(f"SELECT store_id, product_id, feature_date FROM {TABLE} LIMIT 1").first()
    if sample is None:
        raise RuntimeError(f"{TABLE} is empty: run 08 first")
    probe_lookup(lambda key: workspace.serving_endpoints.query(ENDPOINT, dataframe_records=[key]).predictions,
                 {"store_id": sample["store_id"], "product_id": sample["product_id"], "sale_date": sample["feature_date"]})
    set_access(endpoint.id, plan)

    # Only reached when the endpoint serves the published window: v_feature_freshness reads this log
    spark.sql(f"INSERT INTO {fq('feature_deploy_log')} VALUES (:build_id, :action, :model_version, :point_version, "
              ":p10_version, :p90_version, :first_date, :last_date, :code_hash, current_timestamp())",
              args={"build_id": published["build_id"], "action": "updated" if action == "update" else "unchanged",
                    "model_version": version, **tags})
    print(f"endpoint {ENDPOINT} serves {MODEL_NAME} version {version} ({action})")


# COMMAND ----------

{"publish": publish, "deploy": deploy}[STEP]()
