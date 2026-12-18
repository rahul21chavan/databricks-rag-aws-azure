import os

# Import the agent module without building the serving instance (needs a workspace)
os.environ.setdefault("RAG_AGENT_SKIP_SET_MODEL", "1")
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
