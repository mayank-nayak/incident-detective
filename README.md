# Incident Detective

A small online shop that visitors can break, and an AI agent that finds the cause and shows its evidence. A public scoreboard will show how often the agent is right.

Status: the shop and three ways to break it work. The agent is next.

- [How the shop works](docs/shop.md), and how to break it
- [Agent step 1](docs/agent-1.md): a tiny agent with one tool

Everything is in `api/`: the shop (`shop`), the faults (`incidents`) and the agent (`agent`).

## Run locally

```bash
cd api
uv sync
uv run python -m shop.run --reload     # the shop, at http://localhost:8000
uv run python -m incidents.make all    # break three copies of it, and keep the evidence
uv run pytest
```

The checks in `test_agent_1_tiny.py` fail until agent step 1 is written.
