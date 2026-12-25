# Agent step 1: a tiny agent with one tool

About one hour. You write a small agent that searches a log file and explains why some product pages fail. It does not need the shop, only the sample log in `api/samples/shop.jsonl`. Later you give the same loop more tools.

You write all three parts in `api/src/agent/tiny.py`.

## Before you start (10 minutes)

1. Create an API key in the [Claude Console](https://platform.claude.com/). It is billed separately from a Claude subscription. Set a low monthly spend limit there too.
2. In `api/`, run `uv sync`, then `cp .env.example .env`. Paste your key into `.env`. Git ignores that file. Never put the key anywhere else.

The checks use a scripted stand-in for the model, so running them costs nothing and does not need the key:

```bash
uv run pytest tests/test_agent_1_tiny.py
```

## Part 1: `search_logs` (10 minutes)

Return the lines that contain `text`, ignoring upper and lower case.

- Return at most `limit` lines, and say so when there were more. Everything you return is text the model has to read, and you pay for it.
- When nothing matches, say that in words.

## Part 2: `SEARCH_LOGS_TOOL` (10 minutes)

The model never sees your function. It sees only this dictionary, so the description is how it learns what the tool is for.

```python
{
    "name": "search_logs",
    "description": "...",
    "input_schema": {
        "type": "object",
        "properties": {"text": {"type": "string", "description": "..."}},
        "required": ["text"],
    },
}
```

In the description, say what the logs contain, what one line looks like, and what comes back.

## Part 3: `run_agent` (30 minutes)

The API remembers nothing between calls. You keep the conversation in a list and send all of it every time.

1. Start `messages` with the question: `{"role": "user", "content": question}`.
2. Call `client.messages.create(...)` with `model=MODEL`, `max_tokens=16000`, `system=SYSTEM`, `tools=[SEARCH_LOGS_TOOL]` and `messages=messages`.
3. Look at `response.stop_reason`:
   - `"end_turn"`: the model is finished. Return the text from the blocks whose `type` is `"text"`.
   - `"tool_use"`: it wants something searched. Go to step 4.
   - anything else: raise a `RuntimeError` with the reason. The answer is cut off or was declined, so do not return it.
4. Add the model's whole reply: `{"role": "assistant", "content": response.content}`.
5. Run every block whose `type` is `"tool_use"`. Its arguments are in `block.input`.
6. Add one user message that holds all the results:

   ```python
   {"type": "tool_result", "tool_use_id": block.id, "content": "..."}
   ```

   If the model asks for a tool that does not exist, return a result that says so, with `"is_error": True`.
7. Go back to step 2. After `MAX_STEPS` calls without an answer, raise a `RuntimeError`.

Two traps:

- `response.content` is a list of blocks, and the first is often a `thinking` block. Pick blocks by `type`, never by position.
- In step 4, send back every block unchanged, thinking included. The model needs its own reasoning to carry on.

## Try it for real

```bash
uv run --env-file .env python -m agent.tiny
```

Print each search inside your loop so you can watch it work. A good answer says which product fails and what happened to it before the failures began. If the agent stops at the error message, improve `SYSTEM` or the tool description and run it again. The model is Claude Haiku 5.5, the cheapest current one, so a run should cost well under a cent.

## Be ready to explain

- Why write this loop yourself when the SDK has a tool runner that does it?
- What stops the agent from running forever?
- Why does each step cost more than the one before?

## When you are done

All 12 checks pass and one real run gives a sensible answer. Then ask for a review. Next, the agent gets the shop's real evidence and three more tools: read metrics, list changes and open one change.
