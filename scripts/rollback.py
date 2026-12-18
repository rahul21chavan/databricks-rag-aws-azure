"""Roll production back to the previous champion in one command.

    python scripts/rollback.py --target prod --catalog rag_prod --schema rag [--version 7]

Points @champion at the previous version (or the one you name) and redeploys it.
Model Serving swaps versions with zero downtime. Needs `databricks-agents` and `mlflow`
and Databricks auth (DATABRICKS_HOST + OAuth or a profile).
"""

import argparse

from databricks import agents
from mlflow.tracking import MlflowClient

parser = argparse.ArgumentParser()
parser.add_argument("--target", required=True, choices=["dev", "staging", "prod"])
parser.add_argument("--catalog", required=True)
parser.add_argument("--schema", default="rag")
parser.add_argument("--model", default="rag_agent")
parser.add_argument("--endpoint", default="rag-agent")
parser.add_argument("--version", help="version to restore; default: the @previous alias")
args = parser.parse_args()

name = f"{args.catalog}.{args.schema}.{args.model}"
client = MlflowClient(registry_uri="databricks-uc")
current = client.get_model_version_by_alias(name, "champion").version
target = args.version or client.get_model_version_by_alias(name, "previous").version
if str(target) == str(current):
    raise SystemExit(f"v{target} is already @champion")

print(f"Rolling {name} back from v{current} to v{target}")
agents.deploy(
    name, int(target), endpoint_name=f"{args.endpoint}-{args.target}", scale_to_zero=args.target != "prod"
)
client.set_registered_model_alias(name, "champion", target)
client.set_registered_model_alias(name, "previous", current)
print("Done. The endpoint switches over once the restored version is ready.")
