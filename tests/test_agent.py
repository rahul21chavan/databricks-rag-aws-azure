from types import SimpleNamespace

import pytest
from mlflow.types.responses import ResponsesAgentRequest

from rag_app.agent import RAGAgent
from rag_app.prompts import NO_CONTEXT_ANSWER, SYSTEM_PROMPT, build_messages, format_sources
from rag_app.retriever import rows_to_documents

CONFIG = {"index_name": "c.s.idx", "llm_endpoint": "llm", "top_k": 3, "temperature": 0.0, "max_tokens": 50}

DOCS = [
    {
        "id": "abc",
        "page_content": "Full-time employees get 25 days of paid annual leave.",
        "metadata": {
            "doc_path": "/Volumes/c/s/v/handbook.md",
            "doc_title": "handbook",
            "page": 1,
            "score": 0.9,
        },
    }
]


class FakeLLM:
    """Mimics the OpenAI client: llm.chat.completions.create(...)"""

    def __init__(self, text="You get 25 days [1]."):
        self.text = text
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("stream"):
            return iter(
                SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=part))])
                for part in ["You get ", "25 days ", "[1]."]
            )
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.text))])


def request(*messages):
    return ResponsesAgentRequest(input=[{"role": r, "content": c} for r, c in messages])


def test_predict_returns_answer_and_sources():
    llm = FakeLLM()
    agent = RAGAgent(CONFIG, retriever=lambda q: DOCS, llm_client=llm)
    resp = agent.predict(request(("user", "How much leave do I get?")))
    assert resp.output[0].content[0]["text"] == "You get 25 days [1]."
    assert resp.custom_outputs["sources"][0]["doc_path"] == "/Volumes/c/s/v/handbook.md"
    sent = llm.calls[0]
    assert sent["model"] == "llm" and sent["max_tokens"] == 50
    assert sent["messages"][0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert "[1] handbook, page 1" in sent["messages"][-1]["content"]


def test_no_documents_means_no_llm_call():
    llm = FakeLLM()
    agent = RAGAgent(CONFIG, retriever=lambda q: [], llm_client=llm)
    resp = agent.predict(request(("user", "Unknown topic?")))
    assert resp.output[0].content[0]["text"] == NO_CONTEXT_ANSWER
    assert llm.calls == []


def test_history_is_passed_to_the_model():
    llm = FakeLLM()
    agent = RAGAgent(CONFIG, retriever=lambda q: DOCS, llm_client=llm)
    agent.predict(request(("user", "Leave?"), ("assistant", "25 days [1]."), ("user", "And carry over?")))
    roles = [m["role"] for m in llm.calls[0]["messages"]]
    assert roles == ["system", "user", "assistant", "user"]
    assert llm.calls[0]["messages"][-1]["content"].endswith("Question: And carry over?")


def test_request_must_end_with_user_message():
    agent = RAGAgent(CONFIG, retriever=lambda q: DOCS, llm_client=FakeLLM())
    with pytest.raises(ValueError):
        agent.predict(request(("assistant", "hello")))


def test_stream_emits_deltas_then_done():
    agent = RAGAgent(CONFIG, retriever=lambda q: DOCS, llm_client=FakeLLM())
    events = list(agent.predict_stream(request(("user", "Leave?"))))
    deltas = [e.delta for e in events if e.type == "response.output_text.delta"]
    assert "".join(deltas) == "You get 25 days [1]."
    assert events[-1].type == "response.output_item.done"
    assert events[-1].item["content"][0]["text"] == "You get 25 days [1]."
    assert events[-1].custom_outputs["sources"][0]["ref"] == 1


def test_rows_to_documents_maps_columns():
    result = {
        "manifest": {
            "columns": [{"name": n} for n in ["chunk_id", "doc_path", "doc_title", "page", "text", "score"]]
        },
        "result": {"data_array": [["id1", "/Volumes/x.pdf", "x", 3.0, "hello", 0.71]]},
    }
    docs = rows_to_documents(result)
    assert docs == [
        {
            "id": "id1",
            "page_content": "hello",
            "metadata": {"doc_path": "/Volumes/x.pdf", "doc_title": "x", "page": 3, "score": 0.71},
        }
    ]
    assert rows_to_documents({"manifest": {"columns": []}, "result": {}}) == []


def test_context_is_capped():
    many = [dict(DOCS[0], page_content="x" * 5000) for _ in range(10)]
    assert len(format_sources(many, max_chars=12000)) < 12000
    assert build_messages("q", many)[-1]["content"].count("[") <= 3
