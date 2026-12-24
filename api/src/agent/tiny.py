"""Step 1: a tiny agent with one tool. Steps are in docs/agent-1.md.

uv run --env-file .env python -m agent.tiny
"""

import sys
from pathlib import Path

import anthropic

MODEL = "claude-haiku-5-5"
MAX_STEPS = 10
SAMPLE_LOG = Path(__file__).parents[2] / "samples" / "shop.jsonl"
QUESTION = "Some product pages are failing. Find out why."
SYSTEM = "You investigate problems in an online shop by searching its logs."


def search_logs(path: Path, text: str, limit: int = 20) -> str:
    """Return the log lines that contain `text`, as one string for the model to read."""
    raise NotImplementedError("Part 1: search the log file")


# Part 2: describe search_logs to the model.
SEARCH_LOGS_TOOL: dict = {}


def run_agent(client: anthropic.Anthropic, question: str, log_path: Path = SAMPLE_LOG) -> str:
    """Ask the question, run the searches the model asks for, and return its answer."""
    raise NotImplementedError("Part 3: the agent loop")


if __name__ == "__main__":
    print(run_agent(anthropic.Anthropic(), " ".join(sys.argv[1:]) or QUESTION))
