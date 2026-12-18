// Diagram content. Coordinates are in pixels on a whiteboard canvas.
// Edit here, then: npm run build && node render.mjs

const W = 280, H = 100;
const box = (id, x, y, label, sub, fill = "white", w = W, h = H) => ({ id, x, y, w, h, label, sub, fill });
const note = (id, x, y, w, h, fill, lines) => ({ id, x, y, w, h, kind: "note", fill, label: lines.join("\n") });
const zone = (id, x, y, w, h, label, stroke, fill) => ({ id, x, y, w, h, kind: "zone", label, stroke, fill });

// ------------------------------------------------------------------ 1. requirements
const requirements = {
  name: "01-requirements-whiteboard",
  title: "What you need before you start",
  subtitle: "Tick every sticky note, then follow docs/02 (AWS) or docs/03 (Azure). Pick ONE cloud per workspace; the code is the same.",
  width: 1880, height: 930,
  nodes: [
    note("dbx", 40, 120, 350, 330, "red", [
      "Databricks workspace",
      "[ ] Premium tier, Unity Catalog on",
      "[ ] Serverless jobs + Model Serving",
      "[ ] AI Search (Vector Search) and",
      "     Foundation Model APIs in region",
      "[ ] You: workspace admin + rights to",
      "     CREATE CATALOG, CREDENTIAL,",
      "     EXTERNAL LOCATION",
      "[ ] Account admin (once): service",
      "     principal + GitHub OIDC policy",
      "[ ] Metastore attached to workspace",
    ]),
    note("aws", 410, 120, 350, 330, "orange", [
      "AWS (if Databricks on AWS)",
      "[ ] AWS account, same region",
      "     as the workspace",
      "[ ] Rights: create S3 bucket,",
      "     IAM role + policy",
      "[ ] Role trusts Databricks UC role",
      "     with YOUR external ID",
      "[ ] Optional: Bedrock model access",
      "[ ] Terraform state bucket",
      "[ ] IAM role for GitHub OIDC",
    ]),
    note("azure", 780, 120, 350, 330, "blue", [
      "Azure (if Azure Databricks)",
      "[ ] Subscription, same region",
      "[ ] Contributor on resource group",
      "[ ] Owner or User Access Admin",
      "     on the storage account",
      "[ ] ADLS Gen2 (hierarchical ns)",
      "[ ] Access Connector for Azure",
      "     Databricks (managed identity)",
      "[ ] Optional: Azure OpenAI quota",
      "[ ] Entra app + federated cred",
    ]),
    note("tools", 1150, 120, 340, 330, "green", [
      "Tools (laptop or CI)",
      "[ ] Databricks CLI (bundles)",
      "[ ] Terraform >= 1.6",
      "[ ] Python 3.10+ (3.12 tested)",
      "[ ] aws CLI or az CLI, logged in",
      "[ ] GitHub repo + environments:",
      "     staging-aws, prod-aws",
      "     staging-azure, prod-azure",
      "[ ] Required reviewers on prod-*",
    ]),
    note("people", 1510, 120, 330, 330, "purple", [
      "Decisions + people",
      "[ ] Who uploads documents?",
      "[ ] Who may ask questions?",
      "[ ] Which LLM: Databricks-hosted,",
      "     Bedrock or Azure OpenAI?",
      "[ ] Data classification OK for",
      "     an LLM to read it?",
      "[ ] Who approves prod releases?",
      "[ ] Budget: AI Search endpoint",
      "     and prod endpoint run 24/7",
    ]),
    zone("flow", 40, 490, 1800, 210, "How Databricks reaches your storage (same idea on both clouds)", "#5f3dc4"),
    box("jobs", 80, 550, "RAG jobs", "serverless compute", "white", 260),
    box("loc", 445, 550, "External location", "+ catalog, volume (UC)", "purple", 260),
    box("cred", 810, 550, "Storage credential", "Unity Catalog object", "purple", 260),
    box("ident", 1175, 550, "Cloud identity", "AWS: IAM role\nAzure: Access Connector", "orange", 260),
    box("store", 1540, 550, "Your storage", "AWS: S3 bucket\nAzure: ADLS Gen2 container", "blue", 280),
    box("s1", 40, 760, "1. terraform apply", "infra/aws or infra/azure", "gray", 330),
    box("s2", 410, 760, "2. GitHub env vars", "DATABRICKS_HOST, CLIENT_ID", "gray", 330),
    box("s3", 780, 760, "3. bundle deploy", "jobs + wheel + experiment", "gray", 330),
    box("s4", 1150, 760, "4. upload documents", "to raw_docs/ in your bucket", "gray", 330),
    box("s5", 1520, 760, "5. run rag_release", "ingest, index, gate, deploy", "green", 320),
  ],
  edges: [
    { from: "jobs", to: "loc", label: "reads files" },
    { from: "loc", to: "cred", label: "uses" },
    { from: "cred", to: "ident", label: "assumes" },
    { from: "ident", to: "store", label: "read+write\nonly this" },
    { from: "s1", to: "s2" }, { from: "s2", to: "s3" }, { from: "s3", to: "s4" }, { from: "s4", to: "s5" },
  ],
};

// ------------------------------------------------------------------ 2/3. architecture per cloud
function architecture(cloud) {
  const aws = cloud === "aws";
  const c = aws
    ? {
        name: "02-architecture-aws", title: "Databricks RAG on AWS: architecture",
        account: "Your AWS account", color: "#e8590c", fill: "orange",
        store: ["S3 bucket", "raw_docs/   managed/\nprivate, versioned, SSE"],
        ident: ["IAM role", "trusts Databricks UC role\n+ external ID, self-assume"],
        upload: ["Document producers", "aws s3 cp, apps, DataSync"],
        apps: ["Your apps", "Lambda, ECS, API Gateway\nOAuth M2M service principal"],
        llm: ["Amazon Bedrock (optional)", "Claude, Llama, ... via\nIAM user: InvokeModel only"],
        cred: "rag-<env>-s3",
      }
    : {
        name: "03-architecture-azure", title: "Databricks RAG on Azure: architecture",
        account: "Your Azure subscription", color: "#1971c2", fill: "blue",
        store: ["ADLS Gen2 container", "abfss://rag@<account>...\nHNS, soft delete, no keys"],
        ident: ["Access Connector", "managed identity with\nStorage Blob Data Contributor"],
        upload: ["Document producers", "azcopy, Data Factory, apps"],
        apps: ["Your apps", "Functions, App Service, APIM\nOAuth M2M service principal"],
        llm: ["Azure OpenAI (optional)", "GPT deployment, key kept\nin a Databricks secret scope"],
        cred: "rag-<env>-adls",
      };
  return {
    name: c.name, title: c.title,
    subtitle: "Data flows left to right on top (ingest), questions flow through the bottom lane (serve). Everything governed by Unity Catalog.",
    width: 1980, height: 1090,
    nodes: [
      zone("acct", 30, 120, 450, 940, c.account, c.color),
      zone("dbx", 510, 120, 1440, 940, "Databricks workspace (serverless)", "#c92a2a"),
      zone("uc", 540, 160, 1010, 330, "Unity Catalog: catalog rag_<env>, schema rag", "#5f3dc4"),
      zone("ai", 540, 520, 1380, 370, "Mosaic AI: evaluate, register, serve", "#2b8a3e"),
      box("ident", 80, 190, c.ident[0], c.ident[1], c.fill, 350, 110),
      box("store", 80, 360, c.store[0], c.store[1], c.fill, 350, 110),
      box("upload", 80, 540, c.upload[0], c.upload[1], "gray", 350, 100),
      box("apps", 80, 740, c.apps[0], c.apps[1], "gray", 350, 110),
      box("llmx", 80, 910, c.llm[0], c.llm[1], c.fill, 350, 110),
      box("cred", 570, 210, "Storage credential", c.cred, "purple", 260),
      box("loc", 920, 210, "External location", "+ grants (least privilege)", "purple", 260),
      box("jobs", 1610, 190, "Serverless jobs", "rag_refresh: on file arrival\nrag_release: from CI/CD", "green", 300, 110),
      box("vol", 570, 370, "Volume raw_docs", "/Volumes/rag_<env>/rag/...", "blue", 260),
      box("bronze", 920, 370, "raw_documents", "bronze: Auto Loader", "blue", 260),
      box("silver", 1270, 370, "document_chunks", "silver: parse, chunk, CDF", "blue", 260),
      box("index", 1620, 370, "AI Search index", "Delta Sync, hybrid search\ngte-large-en embeddings", "teal", 280, 110),
      box("eval", 570, 580, "Evaluation gate", "MLflow LLM judges\non conf/eval_set.jsonl", "green", 260, 110),
      box("model", 920, 580, "rag_agent (UC model)", "@challenger -> @champion", "purple", 260, 110),
      box("endpoint", 1270, 580, "rag-agent-<env>", "Model Serving endpoint\nResponsesAgent + AI Gateway", "red", 260, 110),
      box("fm", 1620, 580, "LLM endpoint", "Foundation Model API\nor external model", "teal", 280, 110),
      box("mlflow", 570, 770, "MLflow experiment", "runs, scores, traces", "white", 260),
      box("infer", 1270, 770, "Inference tables", "every request + answer (UC)", "white", 260),
    ],
    edges: [
      { from: "cred", to: "ident", label: "assumes", sides: ["left", "right"] },
      { from: "cred", to: "loc", label: "used by" },
      { from: "store", to: "vol", label: "files in raw_docs/" },
      { from: "upload", to: "store", label: "upload" },
      { from: "vol", to: "bronze", label: "Auto Loader" },
      { from: "bronze", to: "silver", label: "parse, chunk,\nMERGE" },
      { from: "silver", to: "index", label: "CDF sync +\nembeddings" },
      { from: "jobs", to: "index", label: "trigger sync", dashed: true, sides: ["bottom", "top"] },
      { from: "eval", to: "model", label: "pass =>\n@champion" },
      { from: "model", to: "endpoint", label: "agents.deploy" },
      { from: "endpoint", to: "index", label: "1. retrieve top-k", sides: ["top", "bottom"], start: [1460, 580], end: [1700, 480] },
      { from: "endpoint", to: "fm", label: "2. generate" },
      { from: "endpoint", to: "infer", label: "logs", sides: ["bottom", "top"] },
      { from: "eval", to: "mlflow", label: "scores", sides: ["bottom", "top"], labelAt: [700, 757] },
      { from: "apps", to: "endpoint", label: "POST /invocations", via: [[495, 795], [495, 735], [1330, 735]], end: [1330, 690], labelAt: [800, 735] },
      { from: "fm", to: "llmx", label: "optional external model", dashed: true, via: [[1760, 1010]], start: [1760, 690], end: [430, 1010], labelAt: [1100, 1010] },
    ],
  };
}

// ------------------------------------------------------------------ 4. release flow
const tasks = [
  ["setup", "tables, volumes"], ["ingest", "Auto Loader + MERGE"], ["sync index", "AI Search"],
  ["log + register", "@challenger"], ["evaluate gate", "LLM judges vs\nthresholds"],
  ["deploy", "@champion,\nzero downtime"], ["smoke test", "real request"],
];
const release = {
  name: "04-release-flow",
  title: "Production release, end to end",
  subtitle: "Same pipeline for AWS and Azure: the GitHub environment (staging-aws, prod-azure, ...) decides which workspace it lands in.",
  width: 1900, height: 1060,
  nodes: [
    box("dev", 40, 140, "Developer", "branch + commit", "gray", 240, 110),
    box("pr", 340, 140, "Pull request", "review", "gray", 240, 110),
    box("ci", 640, 130, "CI (ci.yml)", "ruff + unit tests\nSpark + Delta MERGE test\nterraform validate aws/azure", "green", 400, 130),
    box("merge", 1100, 140, "Merge to main", "release.yml starts", "gray", 300, 110),
    box("stg", 1460, 140, "Deploy staging", "bundle deploy -t staging\nfor each cloud", "yellow", 400, 110),
    zone("job", 30, 320, 1840, 210, "rag_release job (serverless, identical in staging and prod)", "#2b8a3e"),
    ...tasks.map(([l, s], i) => box(`t${i}`, 60 + i * 260, 380, l, s, i === 4 ? "orange" : "green", 220, 110)),
    box("fail", 1100, 560, "Gate fails", "job stops, nothing deployed", "red", 300, 90),
    box("tag", 40, 760, "git tag v1.2.3", "staging was green", "gray", 280, 110),
    box("approve", 380, 760, "Approval", "required reviewers on\nprod-<cloud> environment", "yellow", 320, 110),
    box("prod", 760, 760, "Deploy prod", "bundle deploy -t prod\n+ the same rag_release job", "yellow", 320, 110),
    box("live", 1140, 760, "Live", "@champion serves\nrag-agent-prod", "teal", 300, 110),
    box("monitor", 1500, 760, "Monitor", "inference tables, traces,\nAI Gateway usage", "blue", 340, 110),
    box("rollback", 1140, 930, "Rollback", "scripts/rollback.py\n=> @previous, zero downtime", "red", 300, 100),
  ],
  edges: [
    { from: "dev", to: "pr" }, { from: "pr", to: "ci" }, { from: "ci", to: "merge" }, { from: "merge", to: "stg" },
    { from: "stg", to: "t0", label: "run", start: [1660, 250], via: [[1660, 300], [170, 300]], end: [170, 380] },
    ...tasks.slice(1).map((_, i) => ({ from: `t${i}`, to: `t${i + 1}` })),
    { from: "t4", to: "fail", dashed: true, color: "#c92a2a", sides: ["bottom", "top"] },
    { from: "t6", to: "tag", label: "staging green", start: [1730, 490], via: [[1730, 700], [180, 700]], end: [180, 760], labelAt: [1550, 700] },
    { from: "tag", to: "approve" }, { from: "approve", to: "prod" }, { from: "prod", to: "live" }, { from: "live", to: "monitor" },
    { from: "live", to: "rollback", dashed: true, color: "#c92a2a", sides: ["bottom", "top"], label: "if needed" },
  ],
};

export const DIAGRAMS = [requirements, architecture("aws"), architecture("azure"), release];
