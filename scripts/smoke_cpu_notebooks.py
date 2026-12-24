"""Execute only the CPU-safe parser and deterministic-agent notebook cells."""

import json
import os
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
with tempfile.TemporaryDirectory(prefix="ats-notebook-smoke-") as artifacts:
    os.environ["ATS_NOTEBOOK_ARTIFACT_DIR"] = artifacts
    for filename in ("01_Resume_Processing.ipynb", "04_Agentic_ATS.ipynb"):
        notebook = json.loads((ROOT / "notebooks" / filename).read_text(encoding="utf-8"))
        namespace = {"__name__": "__main__"}
        for cell_index, cell in enumerate(notebook["cells"]):
            if cell["cell_type"] == "code":
                exec("".join(cell["source"]), namespace, namespace)
        print(f"{filename}: CPU-safe code cells executed")
