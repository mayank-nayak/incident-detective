"""Checks for docs/agent-1.md. A scripted stand-in plays the model, so these cost nothing."""

import json

import pytest
from anthropic.types import Message

from agent.tiny import MAX_STEPS, MODEL, SAMPLE_LOG, SEARCH_LOGS_TOOL, run_agent, search_logs

THINKING = {"type": "thinking", "thinking": "", "signature": "signed"}


def reply(stop_reason, *content):
    return Message.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": MODEL,
            "content": list(content),
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
    )


def text(value):
    return {"type": "text", "text": value}


def search(call_id, query, name="search_logs"):
    return {"type": "tool_use", "id": call_id, "name": name, "input": {"text": query}}


class ScriptedClient:
    """Gives prepared replies in order and remembers every request."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.messages = self

    def create(self, **request):
        # Copied, because the loop keeps adding to the same list.
        self.requests.append(request | {"messages": list(request["messages"])})
        assert self.replies, "the agent asked again after the model had finished"
        return self.replies.pop(0)


def results_in(message):
    assert message["role"] == "user"
    return {block["tool_use_id"]: block for block in message["content"]}


# Part 1


def test_search_finds_matching_lines():
    lines = search_logs(SAMPLE_LOG, "product_updated").splitlines()
    entries = [json.loads(line) for line in lines if line.startswith("{")]
    assert [entry["product_id"] for entry in entries] == [7]


def test_search_ignores_upper_and_lower_case():
    assert "TypeError" in search_logs(SAMPLE_LOG, "typeerror")


def test_search_stops_at_the_limit():
    found = search_logs(SAMPLE_LOG, "request", limit=5)
    assert sum(line.startswith("{") for line in found.splitlines()) == 5


def test_search_says_when_nothing_matches():
    assert search_logs(SAMPLE_LOG, "no such words").strip(), (
        "an empty answer tells the model little"
    )


# Part 2


def test_tool_description():
    assert SEARCH_LOGS_TOOL["name"] == "search_logs"
    assert len(SEARCH_LOGS_TOOL["description"]) > 40, "say what it searches and when to use it"
    schema = SEARCH_LOGS_TOOL["input_schema"]
    assert schema["type"] == "object"
    assert schema["properties"]["text"]["type"] == "string"
    assert schema["required"] == ["text"]


# Part 3


def test_answers_without_searching():
    client = ScriptedClient(reply("end_turn", THINKING, text("All fine.")))
    assert run_agent(client, "Is the shop up?") == "All fine."
    request = client.requests[0]
    assert request["model"] == MODEL
    assert request["tools"] == [SEARCH_LOGS_TOOL]
    assert request["messages"] == [{"role": "user", "content": "Is the shop up?"}]


def test_searches_then_answers():
    asks = reply("tool_use", THINKING, text("Looking."), search("call_1", "TypeError"))
    client = ScriptedClient(asks, reply("end_turn", text("Product 7 has no price.")))

    assert run_agent(client, "Why?") == "Product 7 has no price."

    question, assistant, results = client.requests[1]["messages"]
    assert question["role"] == "user"
    assert assistant["role"] == "assistant"
    assert list(assistant["content"]) == asks.content, "send back every block, thinking included"
    assert "TypeError" in str(results_in(results)["call_1"]["content"])


def test_two_searches_at_once_are_answered_together():
    asks = reply("tool_use", search("call_1", "TypeError"), search("call_2", "product_updated"))
    client = ScriptedClient(asks, reply("end_turn", text("Done.")))
    run_agent(client, "Why?")
    results = results_in(client.requests[1]["messages"][-1])
    assert set(results) == {"call_1", "call_2"}
    assert "product_updated" in str(results["call_2"]["content"])


def test_unknown_tool_is_reported_to_the_model():
    asks = reply("tool_use", search("call_1", "x", name="restart_shop"))
    client = ScriptedClient(asks, reply("end_turn", text("Done.")))
    run_agent(client, "Why?")
    assert results_in(client.requests[1]["messages"][-1])["call_1"]["is_error"] is True


def test_gives_up_after_max_steps():
    asks = [reply("tool_use", search(f"call_{i}", "x")) for i in range(MAX_STEPS + 5)]
    client = ScriptedClient(*asks)
    with pytest.raises(RuntimeError):
        run_agent(client, "Why?")
    assert len(client.requests) == MAX_STEPS


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal"])
def test_unfinished_answer_is_not_returned(stop_reason):
    client = ScriptedClient(reply(stop_reason, text("The cause is")))
    with pytest.raises(RuntimeError):
        run_agent(client, "Why?")
    assert client.requests
