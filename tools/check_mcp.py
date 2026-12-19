"""Exercise the real SDK handshake, tool list, typed responses and invalid inputs."""
import asyncio
import os
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = Path(__file__).resolve().parents[1] / "mcp_server.py"


async def main():
    env = {k: os.environ[k] for k in ("PATH", "PYTHONPATH", "PYTHONUTF8") if k in os.environ}
    config = StdioServerParameters(command=sys.executable, args=["-B", str(SERVER)], env=env)
    async with stdio_client(config) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = {t.name for t in (await session.list_tools()).tools}
        assert tools == {"list_models", "compare_models", "top_errors"}
        inventory = (await session.call_tool("list_models", {})).structuredContent
        assert inventory["valid"] == 6853 and len(inventory["models"]) == 7
        result = (await session.call_tool("compare_models", {"base": "lgb", "candidate": "vote"})).structuredContent
        assert result["net"] == 139 and result["regressed"] == 641 and result["corrected"] == 780
        errors = (await session.call_tool("top_errors", {"model": "vote", "limit": 1})).structuredContent
        assert errors["groups"][0]["count"] == 263
        assert (await session.call_tool("top_errors", {"model": "vote", "limit": -3})).isError
        print("OK: handshake, discovery, three read-only tools and invalid argument handling.")


if __name__ == "__main__":
    asyncio.run(main())
