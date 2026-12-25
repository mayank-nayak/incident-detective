import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from incidents.changes import FAULTS
from incidents.make import make_incident


@pytest.fixture(scope="module")
def incidents(tmp_path_factory):
    """All three at the same time, so this also checks that copies do not disturb each other.

    make_incident itself raises when a fault does not show.
    """
    runs = tmp_path_factory.mktemp("runs")

    def make(name):
        return make_incident(name, runs, seed=1, healthy_seconds=5, broken_seconds=16, rps=20)

    with ThreadPoolExecutor() as pool:
        return dict(zip(FAULTS, pool.map(make, FAULTS), strict=True))


def evidence(folder, name):
    return (folder / "evidence" / name).read_text()


def errors(folder):
    entries = [json.loads(line) for line in evidence(folder, "logs.jsonl").splitlines()]
    return {entry["error"] for entry in entries if "error" in entry}


def test_each_copy_has_only_its_own_problem(incidents):
    assert errors(incidents["bad_release"]) == {"OperationalError: no such column: price_cents"}
    assert errors(incidents["missing_index"]) == set()
    leak = errors(incidents["connection_leak"])
    assert leak
    assert all(error.startswith("PoolTimeout") for error in leak)


@pytest.mark.parametrize("fault", FAULTS)
def test_the_cause_is_one_of_several_changes(incidents, fault):
    changes = json.loads(evidence(incidents[fault], "changes.json"))
    answer = json.loads((incidents[fault] / "answer.json").read_text())
    assert len(changes) == 3
    assert all(change["diff"] for change in changes)
    cause = next(change for change in changes if change["id"] == answer["change_id"])
    assert cause["title"] == FAULTS[fault].change.title


@pytest.mark.parametrize("fault", FAULTS)
def test_the_evidence_does_not_name_the_fault(incidents, fault):
    folder = incidents[fault]
    everything = str(folder) + "".join(
        evidence(folder, name) for name in ("logs.jsonl", "metrics.jsonl", "changes.json")
    )
    for giveaway in [*FAULTS, "fault", "harmless", FAULTS[fault].cause]:
        assert giveaway not in everything


@pytest.mark.parametrize("fault", FAULTS)
def test_the_copy_is_cleaned_up(incidents, fault):
    assert {path.name for path in incidents[fault].iterdir()} == {"evidence", "answer.json"}
