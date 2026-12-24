# Incident Detective

A small online shop that visitors can break, and an AI agent that finds the cause and shows its evidence. A public scoreboard will show how often the agent is right.

Status: day 1 of 7, building the shop.

- `api/`: Python and FastAPI. Today it holds the shop. The agent joins it on day 3.
- `docs/`: the steps for each day. Start with [day 1](docs/day-1.md).

## Run locally

```bash
cd api
uv sync
uv run python -m shop.run --reload    # http://localhost:8000
uv run pytest                         # checks for each part
```
