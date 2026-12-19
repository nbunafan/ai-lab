"""Expose aggregate metrics via stdio. This process never opens the review database."""
from typing import Any
from mcp.server.fastmcp import FastMCP
from reviewlab.metrics import Benchmark

mcp = FastMCP("ReviewLab")
data = Benchmark()


@mcp.tool()
def list_models() -> dict[str, Any]:
    """List valid model IDs, label order, coverage counts and aggregate scores."""
    rows = {k: {"name": name, "accuracy": data.metrics[k]["accuracy"],
                "macro_f1": data.metrics[k]["macro_f1"]} for k, name in data.models.items()}
    return dict(data.info, models=rows)


@mcp.tool()
def compare_models(base: str, candidate: str) -> dict[str, Any]:
    """Count fixes and regressions on matched samples. Differences are percentage points."""
    result = data.compare(base, candidate)
    out = {k: result[k] for k in ("base", "candidate", "corrected", "regressed", "net", "pp", "f1_pp")}
    out["valid"] = data.info["valid"]
    out["net_by_actual"] = {label: sum(result["fixed"][i]) - sum(result["lost"][i])
                            for i, label in enumerate(data.labels)}
    return out


@mcp.tool()
def top_errors(model: str, limit: int = 5) -> dict[str, Any]:
    """Rank off-diagonal groups by count. share_of_actual uses the row total."""
    return {"model": model, "groups": data.top_errors(model, limit)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
