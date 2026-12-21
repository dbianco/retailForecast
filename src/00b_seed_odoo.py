# Databricks notebook source
# MAGIC %md
# MAGIC # 00b - Seed Odoo sample data
# MAGIC
# MAGIC Seeds `/Volumes/workspace/retail_demo/raw/odoo/` with:
# MAGIC
# MAGIC - The pre-extracted Odoo folders from `data/odoo/<model>/` that ride along
# MAGIC   in the bundle: `crm_lead`, `crm_tag`, `crm_team`, `crm_stage`,
# MAGIC   `crm_lost_reason`, `res_partner`, `res_partner_category`, `res_users`.
# MAGIC - Two synthesised F3 id snapshots (`ids_crm_lead/`, `ids_res_partner/`)
# MAGIC   derived from the ids already present in the uploaded `crm_lead` and
# MAGIC   `res_partner` JSONL, so `bronze_odoo_id_snapshots` can infer schema.
# MAGIC
# MAGIC Idempotent: files are overwritten in place every run, the two snapshot
# MAGIC filenames are stable (no accumulation), and empty-kind rows are never
# MAGIC written (only present-ids). A fresh workspace reaches a green
# MAGIC `refresh_pipeline` with no manual upload.
# MAGIC
# MAGIC Skip this notebook entirely when extracting Odoo for real — the
# MAGIC extract script (`odoo/odoo_extract.py`) writes into the same volume
# MAGIC paths and this notebook is harmless (overwrites sample files you then
# MAGIC replace on the next real extract).

# COMMAND ----------

import json
import os
import shutil
from datetime import datetime, timezone

dbutils.widgets.text("source_dir", "/Workspace/Users/dbiancostoneroosterinc@gmail.com/.bundle/retail-demo/dev/files/data/odoo")
dbutils.widgets.text("target_dir", "/Volumes/workspace/retail_demo/raw/odoo")
source_dir = dbutils.widgets.get("source_dir")
target_dir = dbutils.widgets.get("target_dir")

# COMMAND ----------

RECONCILE_MODELS = {"crm_lead": "crm.lead", "res_partner": "res.partner"}

def copy_model(name: str) -> int:
    src_path = os.path.join(source_dir, name)
    if not os.path.isdir(src_path):
        return 0
    dst_path = os.path.join(target_dir, name)
    os.makedirs(dst_path, exist_ok=True)
    copied = 0
    for entry in os.listdir(src_path):
        if entry.startswith("."):
            continue
        src_file = os.path.join(src_path, entry)
        if not os.path.isfile(src_file):
            continue
        shutil.copy2(src_file, os.path.join(dst_path, entry))
        copied += 1
    return copied


def read_ids(model_folder: str) -> list[int]:
    path = os.path.join(target_dir, model_folder)
    ids: list[int] = []
    for entry in sorted(os.listdir(path)):
        if not entry.endswith(".jsonl"):
            continue
        with open(os.path.join(path, entry)) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                if "id" in obj and obj["id"] is not None:
                    ids.append(int(obj["id"]))
    return ids


def write_id_snapshot(folder: str, model: str) -> int:
    ids = read_ids(folder)
    snapshot_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    snapshot_dir = os.path.join(target_dir, f"ids_{folder}")
    os.makedirs(snapshot_dir, exist_ok=True)
    out = os.path.join(snapshot_dir, f"{folder}_ids_seed.jsonl")
    with open(out, "w") as f:
        for i in ids:
            f.write(json.dumps({"id": i, "model": model, "snapshot_at": snapshot_at}) + "\n")
    return len(ids)

# COMMAND ----------

copied: dict[str, int] = {}
for name in os.listdir(source_dir):
    if name.startswith("."):
        continue
    if not os.path.isdir(os.path.join(source_dir, name)):
        continue
    copied[name] = copy_model(name)
print("copied per model:", copied)

snapshots: dict[str, int] = {}
for folder, model in RECONCILE_MODELS.items():
    snapshots[folder] = write_id_snapshot(folder, model)
print("ids seeded per model:", snapshots)

# COMMAND ----------

# Fail fast if nothing got through, so a misconfigured source_dir does not
# masquerade as success.
total_files = sum(copied.values())
total_ids = sum(snapshots.values())
assert total_files > 0, f"seed_odoo copied no files from {source_dir}"
assert total_ids > 0, f"seed_odoo wrote no id snapshots from {target_dir}"
print(f"seed_odoo: {total_files} files copied, {total_ids} ids snapshotted")
