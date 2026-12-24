"""Check all notebook JSON and compile their ordinary Python code cells."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
notebooks = sorted((ROOT / "notebooks").glob("*.ipynb"))
if len(notebooks) != 5:
    raise SystemExit(f"Expected five notebooks, found {len(notebooks)}.")
for path in notebooks:
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("nbformat") != 4:
        raise SystemExit(f"{path.name} is not notebook format 4.")
    code_count = 0
    for index, cell in enumerate(document.get("cells", [])):
        if cell.get("cell_type") != "code":
            continue
        compile("".join(cell.get("source", [])), f"{path.name}:cell-{index}", "exec")
        code_count += 1
    print(f"{path.name}: valid JSON, {code_count} Python code cells compile")
