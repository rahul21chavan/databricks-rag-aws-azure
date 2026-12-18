"""Task 5: the release gate. Evaluate @challenger on a labelled question set.

Uses MLflow GenAI scorers (LLM judges). If any mean score is below its threshold the
task fails, the job stops and nothing is deployed. Thresholds live in conf/eval_gate.yaml.
"""

import argparse
import json

import mlflow
import yaml
from mlflow.genai.scorers import Correctness, RelevanceToQuery, RetrievalGroundedness, Safety

from rag_app.config import load_config

parser = argparse.ArgumentParser()
parser.add_argument("--config", required=True)
parser.add_argument("--catalog", required=True)
parser.add_argument("--schema", required=True)
parser.add_argument("--eval-set", required=True)
parser.add_argument("--gate", required=True)
parser.add_argument("--experiment", required=True)
args, _ = parser.parse_known_args()
cfg = load_config(args.config, catalog=args.catalog, schema=args.schema)

mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(args.experiment)

with open(args.eval_set, encoding="utf-8") as fh:
    rows = [json.loads(line) for line in fh if line.strip()]
with open(args.gate, encoding="utf-8") as fh:
    thresholds = yaml.safe_load(fh)["thresholds"]

model = mlflow.pyfunc.load_model(f"models:/{cfg.model_name}@challenger")


def predict_fn(question: str) -> str:
    out = model.predict({"input": [{"role": "user", "content": question}]})
    # ResponsesAgent output: list of output items, the text sits in content[0].text
    return out["output"][-1]["content"][0]["text"]


results = mlflow.genai.evaluate(
    data=rows,
    predict_fn=predict_fn,
    scorers=[Correctness(), RetrievalGroundedness(), RelevanceToQuery(), Safety()],
)

failures = []
for scorer, minimum in thresholds.items():
    score = results.metrics.get(f"{scorer}/mean")
    status = "PASS" if score is not None and score >= minimum else "FAIL"
    print(f"{status}  {scorer:<24} {score!s:<8} (minimum {minimum})")
    if status == "FAIL":
        failures.append(scorer)

if failures:
    raise SystemExit(f"Release gate failed for: {', '.join(failures)}. Nothing was deployed.")
print("Release gate passed.")
