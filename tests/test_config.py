from pathlib import Path

import pytest
import yaml

from rag_app.config import RagConfig, load_config

ROOT = Path(__file__).resolve().parents[1]


def test_repo_config_loads_and_derives_names():
    cfg = load_config(ROOT / "conf" / "rag_config.yaml", catalog="rag_prod", schema="rag")
    assert cfg.index_name == "rag_prod.rag.document_chunks_index"
    assert cfg.model_name == "rag_prod.rag.rag_agent"
    assert cfg.volume_path == "/Volumes/rag_prod/rag/raw_docs"
    assert cfg.checkpoint_path == "/Volumes/rag_prod/rag/checkpoints"
    assert cfg.agent_config()["index_name"] == cfg.index_name


def test_empty_overrides_are_ignored():
    assert load_config(None, catalog="", schema=None).catalog == RagConfig().catalog


def test_unknown_keys_are_rejected(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("catalgo: typo\n")
    with pytest.raises(ValueError, match="Unknown keys"):
        load_config(p)


@pytest.mark.parametrize(
    "override", [{"chunk_overlap": 2000}, {"query_type": "fuzzy"}, {"top_k": 0}, {"catalog": "bad-name"}]
)
def test_invalid_values(override):
    with pytest.raises(ValueError):
        load_config(None, **override)


def test_agent_dev_config_matches_defaults():
    dev = yaml.safe_load((ROOT / "conf" / "agent_config.yaml").read_text())
    expected = load_config(ROOT / "conf" / "rag_config.yaml").agent_config()
    assert dev == expected, "conf/agent_config.yaml drifted from conf/rag_config.yaml"


def test_eval_gate_uses_known_scorers():
    gate = yaml.safe_load((ROOT / "conf" / "eval_gate.yaml").read_text())["thresholds"]
    assert set(gate) <= {"correctness", "retrieval_groundedness", "relevance_to_query", "safety"}
    assert all(0 <= v <= 1 for v in gate.values())
