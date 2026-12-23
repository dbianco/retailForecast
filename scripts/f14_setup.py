"""F14: the one-time admin setup of the serving step, run from a laptop (``pip install "databricks-sdk>=0.178"``).

    python scripts/f14_setup.py --profile <name> --phase pre   --publisher-principal <app-id> --scoring-principal <app-id>
    python scripts/f14_setup.py --profile <name> --phase post  --publisher-principal <app-id> --scoring-principal <app-id>

``pre`` runs before the first ``retail_daily`` and ``post`` after it, because the grants of ``post`` are on tables that
run creates. The scoring principal needs nothing here: ``08b_publish_online_features.py`` grants it what it reads.
The service principals, their membership of ``retail-hq`` (publisher only) and the Lakebase project are made by the admin.

Exit codes: 0 done, 1 failure or precondition, 2 configuration or credentials. Not run in a workspace yet.
"""
from __future__ import annotations

import argparse
import sys

FEATURE_SCHEMA = "feature_store"


def parse(argv) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--profile", required=True, help="Databricks CLI profile; never DEFAULT")
    parser.add_argument("--phase", required=True, choices=["pre", "post"])
    parser.add_argument("--publisher-principal", required=True, help="application id of the publishing service principal")
    parser.add_argument("--scoring-principal", required=True, help="application id of the scoring service principal")
    parser.add_argument("--catalog", default="workspace")
    parser.add_argument("--schema", default="retail_demo")
    parser.add_argument("--lakebase-project", default="retail-demo")
    return parser.parse_args(argv)


class SdkActions:
    """The two writes that need SDK request types, kept here so that tests need no ``databricks-sdk``."""

    def __init__(self, workspace):
        self.workspace = workspace

    def grant(self, securable_type, full_name, principal, privileges):
        from databricks.sdk.service.catalog import PermissionsChange, Privilege

        change = PermissionsChange(principal=principal, add=[Privilege[name] for name in privileges])
        self.workspace.grants.update(securable_type, full_name, changes=[change])

    def create_publisher_role(self, project, principal):
        from databricks.sdk.service.postgres import Role, RoleAuthMethod, RoleIdentityType, RoleRoleSpec

        spec = RoleRoleSpec(postgres_role=principal, identity_type=RoleIdentityType.SERVICE_PRINCIPAL,
                            auth_method=RoleAuthMethod.LAKEBASE_OAUTH_V1)
        try:
            self.workspace.postgres.create_role(f"projects/{project}/branches/production", Role(spec=spec)).wait()
        except Exception as error:
            if not already_exists(error):
                raise


def already_exists(error: Exception) -> bool:
    return "ALREADY_EXISTS" in str(getattr(error, "error_code", "")) or "AlreadyExists" in type(error).__name__


def connect(profile):
    from databricks.sdk import WorkspaceClient

    workspace = WorkspaceClient(profile=profile)
    return workspace, SdkActions(workspace)


def pre(args, workspace, actions, out):
    try:
        workspace.schemas.create(name=FEATURE_SCHEMA, catalog_name=args.catalog)
        out(f"created schema {args.catalog}.{FEATURE_SCHEMA}")
    except Exception as error:
        if not already_exists(error):
            raise
        out(f"schema {args.catalog}.{FEATURE_SCHEMA} already exists")
    publisher = args.publisher_principal
    actions.grant("catalog", args.catalog, publisher, ["USE_CATALOG"])
    actions.grant("schema", f"{args.catalog}.{FEATURE_SCHEMA}", publisher, ["USE_SCHEMA", "CREATE_TABLE"])
    actions.create_publisher_role(args.lakebase_project, publisher)
    out(f"publisher {publisher}: Unity Catalog schema rights and a Postgres role in project {args.lakebase_project}")
    out(f"USE_SCHEMA on {args.catalog}.{args.schema} comes with --phase post: the first retail_daily creates that schema.")
    out("No Postgres right on schema feature_store is granted here: the online table does not exist yet, and whether the")
    out("publish itself lets the publisher read it back is not verified (gate S6).")
    out("No project permission was granted: whether the publisher needs one is not verified (gate S6).")


def post(args, workspace, actions, out):
    prefix = f"{args.catalog}.{args.schema}"
    table = f"{prefix}.pos_forecast_features"
    if not workspace.tables.exists(table).table_exists:
        out(f"{table} does not exist: run `databricks bundle run retail_daily` first, then --phase post")
        return 1
    publisher = args.publisher_principal
    actions.grant("schema", prefix, publisher, ["USE_SCHEMA"])
    actions.grant("table", table, publisher, ["SELECT"])
    actions.grant("table", f"{prefix}.feature_build_log", publisher, ["SELECT"])
    actions.grant("table", f"{prefix}.feature_publish_log", publisher, ["SELECT", "MODIFY"])
    out(f"publisher {publisher}: USE_SCHEMA on {prefix}, SELECT on the feature table and the build log, "
        "SELECT and MODIFY on the publish log")
    return 0


def main(argv=None, connect=connect, out=print) -> int:
    args = parse(argv)
    profile = args.profile.strip()
    if not profile or profile.upper() == "DEFAULT":
        out("name a Databricks CLI profile; the DEFAULT profile is never used")
        return 2
    try:
        workspace, actions = connect(profile)
        workspace.current_user.me()
    except Exception as error:
        out(f"cannot authenticate with profile {profile}: {error}")
        return 2
    try:
        if args.phase == "pre":
            pre(args, workspace, actions, out)
            return 0
        return post(args, workspace, actions, out)
    except Exception as error:
        out(f"setup failed: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
