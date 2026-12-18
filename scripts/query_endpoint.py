"""Call the deployed agent from any app outside Databricks (AWS Lambda, Azure Function, a laptop).

    export DATABRICKS_HOST=https://<workspace-url>
    export DATABRICKS_CLIENT_ID=...       # service principal with CAN_QUERY on the endpoint
    export DATABRICKS_CLIENT_SECRET=...
    python scripts/query_endpoint.py --endpoint rag-agent-prod "What is the travel policy?"

Uses OAuth machine-to-machine auth through the Databricks SDK, so no personal tokens.
"""

import argparse
import json

from databricks.sdk import WorkspaceClient

parser = argparse.ArgumentParser()
parser.add_argument("question")
parser.add_argument("--endpoint", default="rag-agent-prod")
parser.add_argument("--raw", action="store_true", help="print the full JSON response")
args = parser.parse_args()

w = WorkspaceClient()  # reads DATABRICKS_HOST / CLIENT_ID / CLIENT_SECRET or ~/.databrickscfg
resp = w.api_client.do(
    "POST",
    f"/serving-endpoints/{args.endpoint}/invocations",
    body={"input": [{"role": "user", "content": args.question}]},
)
if args.raw:
    print(json.dumps(resp, indent=2))
else:
    print(resp["output"][-1]["content"][0]["text"])
    for s in (resp.get("custom_outputs") or {}).get("sources", []):
        print(f"  [{s['ref']}] {s['doc_title']} (page {s['page']}) {s['doc_path']}")
