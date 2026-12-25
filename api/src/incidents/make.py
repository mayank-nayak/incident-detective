"""Makes an incident: run a healthy shop, deploy changes that break it, keep the evidence.

    uv run python -m incidents.make missing_index
    uv run python -m incidents.make all

Each incident is a folder in runs/ with a random name:

    evidence/        everything an investigator may read
      logs.jsonl       one log entry per line
      metrics.jsonl    one metrics snapshot every 2 seconds
      changes.json     the changes that were deployed, with diffs
    answer.json      the cause. Only the scoring may read this.
"""

import argparse
import json
import random
import shutil
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from incidents.changes import FAULTS, HARMLESS, Change, Symptom, apply_with_diff
from incidents.shop_copy import ShopCopy

SNAPSHOT_SECONDS = 2


class DidNotBreak(Exception):
    """The fault was deployed, but customers would not have noticed anything."""


def make_incident(
    fault_name: str,
    runs_dir: Path = Path("runs"),
    seed: int | None = None,
    healthy_seconds: float = 15,
    broken_seconds: float = 30,
    rps: float = 10,
) -> Path:
    fault = FAULTS[fault_name]
    rng = random.Random(seed)
    earlier, alongside = rng.sample(HARMLESS, 2)
    # The harmless change goes out in the same deploy as the cause, in either order.
    # Timing alone can then never give the answer away.
    deploy = [fault.change, alongside]
    rng.shuffle(deploy)

    folder = runs_dir.resolve() / uuid.uuid4().hex[:8]
    evidence = folder / "evidence"
    evidence.mkdir(parents=True)
    changes: list[dict] = []
    snapshots: list[dict] = []

    def apply(change: Change) -> str:
        change_id = f"{rng.getrandbits(28):07x}"
        diff = apply_with_diff(change, copy.source)
        changes.append({"id": change_id, "ts": now(), "title": change.title, "diff": diff})
        return change_id

    def watch(seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            time.sleep(SNAPSHOT_SECONDS)
            snapshots.append({"ts": now(), **copy.metrics()})

    try:
        with ShopCopy(folder, rps, metrics_window_seconds=10) as copy:
            apply(earlier)
            copy.start()
            watch(healthy_seconds)
            before = snapshots[-1]

            ids = {change.title: apply(change) for change in deploy}
            copy.restart()
            watch(broken_seconds)

        if not shows(fault.symptom, before, snapshots[-1]):
            raise DidNotBreak(f"{fault_name} did not show its symptom, see {folder}")

        shutil.copy(copy.data_dir / "shop.log", evidence / "logs.jsonl")
        write_lines(evidence / "metrics.jsonl", snapshots)
        write_json(evidence / "changes.json", changes)
        write_json(
            folder / "answer.json",
            {
                "fault": fault_name,
                "change_id": ids[fault.change.title],
                "cause": fault.cause,
                "seed": seed,
            },
        )
    finally:
        # The copy's code and database are no longer needed, whatever happened.
        shutil.rmtree(folder / "app", ignore_errors=True)
        shutil.rmtree(folder / "data", ignore_errors=True)
    copy.output.unlink()
    return folder


def shows(symptom: Symptom, before: dict, after: dict) -> bool:
    old, new = before["routes"].get(symptom.route), after["routes"].get(symptom.route)
    if old is None or new is None or old["errors"]:
        return False
    slower = new["latency_ms"]["p50"] / max(old["latency_ms"]["p50"], 0.1)
    return new["error_rate"] >= symptom.min_error_rate and slower >= symptom.min_p50_ratio


def now() -> str:
    return datetime.now(UTC).isoformat()


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n")


def write_lines(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


def main() -> int:
    parser = argparse.ArgumentParser(description="Break a copy of the shop and keep the evidence.")
    parser.add_argument("fault", choices=[*FAULTS, "all"])
    parser.add_argument("--seed", type=int, help="picks the same harmless changes every time")
    args = parser.parse_args()

    names = list(FAULTS) if args.fault == "all" else [args.fault]
    print(f"Making {len(names)} incident(s), about a minute...", flush=True)
    failed = False
    with ThreadPoolExecutor(max_workers=len(names)) as pool:
        jobs = [(name, pool.submit(make_incident, name, seed=args.seed)) for name in names]
        for name, job in jobs:
            try:
                print(f"{name}: {job.result()}")
            except (DidNotBreak, RuntimeError) as exc:
                failed = True
                print(f"{name}: failed, {exc}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
