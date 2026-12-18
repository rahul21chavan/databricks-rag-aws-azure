"""Task 6: promote @challenger to @champion and roll it out on Model Serving.

`agents.deploy` updates the endpoint in place with zero downtime: the old version keeps
serving until the new one is ready. It also turns on AI Gateway inference tables
(every request and response is logged to Unity Catalog) and MLflow tracing.
"""

import argparse
import time

from databricks import agents
from databricks.sdk import WorkspaceClient
from mlflow.tracking import MlflowClient

from rag_app.config import load_config

parser = argparse.ArgumentParser()
parser.add_argument("--config", required=True)
parser.add_argument("--catalog", required=True)
parser.add_argument("--schema", required=True)
parser.add_argument("--target", required=True)  # dev, staging or prod
parser.add_argument("--version", default="")  # pin a version (used by rollback); default @challenger
args, _ = parser.parse_known_args()
cfg = load_config(args.config, catalog=args.catalog, schema=args.schema)

mlflow_client = MlflowClient(registry_uri="databricks-uc")
version = args.version or mlflow_client.get_model_version_by_alias(cfg.model_name, "challenger").version

# Remember the current champion so a rollback is one command (scripts/rollback.py)
try:
    previous = mlflow_client.get_model_version_by_alias(cfg.model_name, "champion").version
    if str(previous) != str(version):
        mlflow_client.set_registered_model_alias(cfg.model_name, "previous", previous)
except Exception:
    previous = None

endpoint_name = f"{cfg.endpoint_name}-{args.target}"
is_prod = args.target == "prod"
print(f"Deploying {cfg.model_name} v{version} to {endpoint_name} (previous champion: {previous})")

agents.deploy(
    cfg.model_name,
    int(version),
    endpoint_name=endpoint_name,
    scale_to_zero=not is_prod,  # prod stays warm: no cold-start latency for users
    workload_size="Small",
    tags={"app": "rag-agent", "env": args.target},
)
mlflow_client.set_registered_model_alias(cfg.model_name, "champion", version)

# Block until the new version is actually serving, so the smoke test hits it
w = WorkspaceClient()
deadline = time.time() + 45 * 60
while time.time() < deadline:
    ep = w.serving_endpoints.get(endpoint_name)
    ready = ep.state is not None and ep.state.ready is not None and ep.state.ready.value == "READY"
    config = ep.state.config_update.value if ep.state and ep.state.config_update else ""
    if config == "UPDATE_FAILED":
        raise RuntimeError(f"{endpoint_name}: update failed, see Serving > {endpoint_name} > Events")
    updating = config == "IN_PROGRESS"
    if ready and not updating:
        break
    print("  waiting:", ep.state)
    time.sleep(30)
else:
    raise TimeoutError(f"{endpoint_name} did not become ready in 45 minutes")

print(f"{endpoint_name} is serving {cfg.model_name} v{version} (@champion)")
dbutils.jobs.taskValues.set(key="endpoint_name", value=endpoint_name)
