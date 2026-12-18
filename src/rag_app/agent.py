"""The RAG agent, written as an MLflow ResponsesAgent ("models from code").

`jobs/log_register_agent.py` logs this file with `mlflow.pyfunc.log_model(python_model=<this file>)`,
registers it in Unity Catalog and `databricks.agents.deploy` serves it on Model Serving.

Flow for one request:
  user question -> AI Search hybrid retrieval (top_k chunks)
                -> numbered sources + question -> LLM serving endpoint
                -> answer with [n] citations + the source list in custom_outputs
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Generator, Sequence
from pathlib import Path
from typing import Any

import mlflow
from mlflow.entities import SpanType
from mlflow.pyfunc import ResponsesAgent
from mlflow.types.responses import (
    ResponsesAgentRequest,
    ResponsesAgentResponse,
    ResponsesAgentStreamEvent,
)

from rag_app.prompts import NO_CONTEXT_ANSWER, build_messages, citations

Retriever = Callable[[str], list[dict[str, Any]]]

_DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "conf" / "agent_config.yaml"


def _text_of(content: Any) -> str:
    """Message content can be a string or a list of content parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            part.get("text", "") for part in content if isinstance(part, dict) and part.get("text")
        )
    return str(content or "")


def _history(request: ResponsesAgentRequest) -> tuple[str, list[dict[str, str]]]:
    """Split the request into (latest user question, earlier turns)."""
    turns: list[dict[str, str]] = []
    for item in request.input:
        data = item.model_dump() if hasattr(item, "model_dump") else dict(item)
        role = data.get("role")
        if role in {"user", "assistant"}:
            text = _text_of(data.get("content"))
            if text:
                turns.append({"role": role, "content": text})
    if not turns or turns[-1]["role"] != "user":
        raise ValueError("The request must end with a user message.")
    return turns[-1]["content"], turns[:-1]


class RAGAgent(ResponsesAgent):
    def __init__(
        self,
        config: dict[str, Any],
        retriever: Retriever | None = None,
        llm_client: Any | None = None,
    ):
        self.config = config
        self._retriever = retriever
        self._llm = llm_client

    # Lazily created so the module imports quickly and tests can inject fakes
    @property
    def retriever(self) -> Retriever:
        if self._retriever is None:
            from rag_app.retriever import AISearchRetriever

            self._retriever = AISearchRetriever(
                index_name=self.config["index_name"],
                query_type=self.config.get("query_type", "HYBRID"),
                top_k=int(self.config.get("top_k", 5)),
            )
        return self._retriever

    @property
    def llm(self) -> Any:
        if self._llm is None:
            from databricks.sdk import WorkspaceClient

            # OpenAI-compatible client for Databricks serving endpoints (Foundation Model APIs,
            # or an external model endpoint that proxies Amazon Bedrock / Azure OpenAI)
            self._llm = WorkspaceClient().serving_endpoints.get_open_ai_client()
        return self._llm

    @mlflow.trace(span_type=SpanType.RETRIEVER, name="retrieve")
    def retrieve(self, question: str) -> list[dict[str, Any]]:
        return self.retriever(question)

    def _completion_args(self, messages: Sequence[dict[str, str]]) -> dict[str, Any]:
        return {
            "model": self.config["llm_endpoint"],
            "messages": list(messages),
            "temperature": float(self.config.get("temperature", 0.1)),
            "max_tokens": int(self.config.get("max_tokens", 800)),
        }

    @mlflow.trace(span_type=SpanType.LLM, name="generate")
    def generate(self, messages: Sequence[dict[str, str]]) -> str:
        resp = self.llm.chat.completions.create(**self._completion_args(messages))
        return resp.choices[0].message.content or ""

    def predict(self, request: ResponsesAgentRequest) -> ResponsesAgentResponse:
        question, history = _history(request)
        docs = self.retrieve(question)
        answer = self.generate(build_messages(question, docs, history)) if docs else NO_CONTEXT_ANSWER
        return ResponsesAgentResponse(
            output=[self.create_text_output_item(text=answer, id=str(uuid.uuid4()))],
            custom_outputs={"sources": citations(docs)},
        )

    def predict_stream(
        self, request: ResponsesAgentRequest
    ) -> Generator[ResponsesAgentStreamEvent, None, None]:
        question, history = _history(request)
        docs = self.retrieve(question)
        item_id = str(uuid.uuid4())
        if not docs:
            full = NO_CONTEXT_ANSWER
            yield ResponsesAgentStreamEvent(**self.create_text_delta(delta=full, item_id=item_id))
        else:
            parts: list[str] = []
            stream = self.llm.chat.completions.create(
                **self._completion_args(build_messages(question, docs, history)), stream=True
            )
            for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta.content
                if delta:
                    parts.append(delta)
                    yield ResponsesAgentStreamEvent(**self.create_text_delta(delta=delta, item_id=item_id))
            full = "".join(parts)
        yield ResponsesAgentStreamEvent(
            type="response.output_item.done",
            item=self.create_text_output_item(text=full, id=item_id),
            custom_outputs={"sources": citations(docs)},
        )


def load_agent_config() -> dict[str, Any]:
    """In serving, ModelConfig returns the dict logged with the model; locally, the YAML file."""
    path = os.environ.get("RAG_AGENT_CONFIG", str(_DEFAULT_CONFIG))
    return mlflow.models.ModelConfig(development_config=path).to_dict()


# Models-from-code entry point. Skipped when the module is imported by unit tests.
if os.environ.get("RAG_AGENT_SKIP_SET_MODEL") != "1":
    AGENT = RAGAgent(load_agent_config())
    mlflow.models.set_model(AGENT)
