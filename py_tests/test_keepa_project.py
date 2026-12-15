from pathlib import Path
from unittest.mock import patch

from py_src.infrastructure.api import keepa_monthly_sales


def test_keepa_uses_research_project() -> None:
    research = Path(__file__).resolve().parents[3] / "marketar/research-tool"
    with patch.object(keepa_monthly_sales.subprocess, "run") as run:
        run.return_value.stdout = '{"rivals":[{"asin":"one","monthly_sold":3}]}'
        run.return_value.returncode = 0
        assert keepa_monthly_sales.fetch_monthly_sales(["one"]) == {"one": 3}
    assert run.call_args.kwargs["cwd"] == research
    assert run.call_args.args[0][:7] == [
        "uv", "run", "--locked", "--project", str(research), "python", "rival_metrics.py",
    ]
