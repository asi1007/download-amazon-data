from __future__ import annotations

import json
import subprocess
from pathlib import Path


def fetch_monthly_sales(asins: list[str]) -> dict[str, int]:
    if not asins:
        return {}
    research = Path(__file__).resolve().parents[5] / "marketar" / "research-tool"
    completed = subprocess.run(
        [
            "uv", "run", "--locked", "--project", str(research), "python", "rival_metrics.py",
            *asins, "--json", "--limit", str(len(asins)),
        ],
        cwd=research,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if completed.returncode:
        raise RuntimeError(f"Keepaの月販取得に失敗しました（終了コード {completed.returncode}）")
    rivals = json.loads(completed.stdout)["rivals"]
    if not rivals:
        raise RuntimeError("Keepaから対象のライバル商品が1件も返りませんでした")
    return {
        rival["asin"]: rival["monthly_sold"]
        for rival in rivals
        if rival["monthly_sold"] is not None
    }
