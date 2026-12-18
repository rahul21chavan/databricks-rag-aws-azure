"""Static checks on the bundle so broken paths fail in CI, not in the workspace."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return yaml.safe_load((ROOT / path).read_text())


def test_targets_and_catalogs():
    bundle = load("databricks.yml")
    targets = bundle["targets"]
    assert set(targets) == {"dev", "staging", "prod"}
    assert targets["dev"]["mode"] == "development"
    assert targets["prod"]["mode"] == "production"
    assert {t: v["variables"]["catalog"] for t, v in targets.items()} == {
        "dev": "rag_dev",
        "staging": "rag_staging",
        "prod": "rag_prod",
    }


def test_every_task_points_at_an_existing_script():
    jobs = load("resources/rag_jobs.yml")["resources"]["jobs"]
    for job in jobs.values():
        for task in job["tasks"]:
            script = (ROOT / "resources" / task["spark_python_task"]["python_file"]).resolve()
            assert script.exists(), script
            params = task["spark_python_task"]["parameters"]
            assert "--config" in params and "--catalog" in params


def test_release_order_has_gate_before_deploy():
    tasks = load("resources/rag_jobs.yml")["resources"]["jobs"]["rag_release"]["tasks"]
    deps = {t["task_key"]: [d["task_key"] for d in t.get("depends_on", [])] for t in tasks}
    assert deps["deploy"] == ["evaluate_gate"]
    assert deps["evaluate_gate"] == ["log_register_agent"]
    assert deps["smoke_test"] == ["deploy"]


def test_eval_set_is_valid_jsonl():
    import json

    rows = [json.loads(line) for line in (ROOT / "conf" / "eval_set.jsonl").read_text().splitlines() if line]
    assert len(rows) >= 5
    assert all("question" in r["inputs"] and r["expectations"]["expected_facts"] for r in rows)
