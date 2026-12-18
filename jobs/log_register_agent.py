"""Task 4: log the agent with MLflow, register a new version in Unity Catalog.

The new version gets the alias `challenger`. It only becomes `champion` (and is served)
after the evaluation gate passes, see evaluate_agent.py and deploy_agent.py.
"""

import argparse
from importlib.metadata import version
from pathlib import Path

import mlflow
from mlflow.models.resources import DatabricksServingEndpoint, DatabricksVectorSearchIndex
from mlflow.tracking import MlflowClient

import rag_app
from rag_app.config import load_config

parser = argparse.ArgumentParser()
parser.add_argument("--config", required=True)
parser.add_argument("--catalog", required=True)
parser.add_argument("--schema", required=True)
parser.add_argument("--git-sha", default="unknown")
parser.add_argument("--experiment", required=True)
args, _ = parser.parse_known_args()
cfg = load_config(args.config, catalog=args.catalog, schema=args.schema)

mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(args.experiment)

package_dir = Path(rag_app.__file__).parent
agent_config = cfg.agent_config()

# Pin serving dependencies to exactly what this job ran with: no surprises at deploy time.
pip_requirements = [
    f"mlflow=={version('mlflow')}",
    f"databricks-sdk=={version('databricks-sdk')}",
    f"databricks-ai-search=={version('databricks-ai-search')}",
    f"openai=={version('openai')}",
    f"pyyaml=={version('pyyaml')}",
]

example = {"input": [{"role": "user", "content": "What does the onboarding guide say about laptops?"}]}

with mlflow.start_run(run_name=f"rag-agent-{args.git_sha[:8]}") as run:
    mlflow.log_params({"git_sha": args.git_sha, **{k: str(v) for k, v in agent_config.items()}})
    info = mlflow.pyfunc.log_model(
        name="agent",
        python_model=str(package_dir / "agent.py"),
        code_paths=[str(package_dir)],
        model_config=agent_config,
        input_example=example,
        pip_requirements=pip_requirements,
        # Declaring resources lets Model Serving mint short-lived credentials for them:
        # no personal tokens or secrets are needed to call the index and the LLM.
        resources=[
            DatabricksVectorSearchIndex(index_name=cfg.index_name),
            DatabricksServingEndpoint(endpoint_name=cfg.llm_endpoint),
            DatabricksServingEndpoint(endpoint_name=cfg.embedding_endpoint),
        ],
    )
    registered = mlflow.register_model(info.model_uri, cfg.model_name)

client = MlflowClient()
client.set_registered_model_alias(cfg.model_name, "challenger", registered.version)
client.set_model_version_tag(cfg.model_name, registered.version, "git_sha", args.git_sha)

print(f"Registered {cfg.model_name} version {registered.version} as @challenger (run {run.info.run_id})")
dbutils.jobs.taskValues.set(key="model_version", value=str(registered.version))
