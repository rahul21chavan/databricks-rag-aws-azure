"""Task 7: call the live endpoint like a real client would and check the answer shape."""

import argparse

from databricks.sdk import WorkspaceClient

from rag_app.config import load_config

parser = argparse.ArgumentParser()
parser.add_argument("--config", required=True)
parser.add_argument("--catalog", required=True)
parser.add_argument("--schema", required=True)
parser.add_argument("--target", required=True)
parser.add_argument("--question", default="How many days of annual leave do employees get?")
args, _ = parser.parse_known_args()
cfg = load_config(args.config, catalog=args.catalog, schema=args.schema)

endpoint_name = f"{cfg.endpoint_name}-{args.target}"
w = WorkspaceClient()
resp = w.api_client.do(
    "POST",
    f"/serving-endpoints/{endpoint_name}/invocations",
    body={"input": [{"role": "user", "content": args.question}]},
)

text = resp["output"][-1]["content"][0]["text"]
sources = (resp.get("custom_outputs") or {}).get("sources", [])
print("Q:", args.question)
print("A:", text)
for s in sources:
    print(f"  [{s['ref']}] {s['doc_title']} p.{s['page']}")

assert text.strip(), "Empty answer"
assert sources, "No sources returned: is the index empty?"
print("Smoke test passed.")
