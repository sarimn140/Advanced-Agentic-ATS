"""Run the BM25-only synthetic smoke evaluation and save measured output."""

import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "notebooks" / "fixtures"
sys.path.insert(0, str(ROOT))
from backend.app.services.evaluation import evaluate_dataset, validate_dataset


dataset = json.loads((FIXTURES / "synthetic_eval.json").read_text(encoding="utf-8"))
validate_dataset(dataset)
result = evaluate_dataset(dataset, methods=("bm25",), batch_size=32)
payload = {
    "status": "measured local execution",
    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    "runtime": {"python": sys.version, "platform": platform.platform()},
    "dataset": {
        "kind": "synthetic",
        "path": "notebooks/fixtures/synthetic_eval.json",
        "query_count": len(dataset),
        "candidate_count_per_query": len(dataset[0]["candidates"]),
        "judgment_source": "deterministic skill overlap; see notebooks/fixtures/README.md",
    },
    "evaluation": result,
    "interpretation": (
        "This one local BM25-only run verifies the evaluation pipeline on a synthetic fixture. "
        "It does not establish real-world ranking quality, fairness, or expected latency."
    ),
}
output_path = FIXTURES / "outputs" / "bm25_local_measured.json"
output_path.parent.mkdir(parents=True, exist_ok=True)
output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
metrics = result["results"]["bm25"]
print(json.dumps({
    "output": str(output_path.relative_to(ROOT)),
    "metrics": metrics["metrics"],
    "latency_ms": metrics["latency_ms"],
    "cost_per_1000_rankings": result["cost_per_1000_rankings"]["bm25"],
}, indent=2))
