"""Measures a model on the cases: `python -m evals.run tuning sonnet`."""

import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

from pydantic import BaseModel

from ditou.llm import MODELS, InvalidAnswer, Llm, Plan, Twice
from ditou.reading import read_speech
from evals.cases import HERE, Case, Expected, load_cases, load_catalog
from evals.metrics import Result, describe

AT_ONCE = 3
ROUNDS = {"tuning": 1, "final": 3}
RESULTS = HERE / "results"
MEASURED = (
    "ditou/llm.py",
    "ditou/reading.py",
    "ditou/core/speech.py",
    "evals/cases",
    "evals/catalogs",
    "evals/metrics.py",
)


class Measurement(BaseModel):
    model: str
    commit: str
    rounds: list[dict[str, Result]]


def git(*arguments: str) -> str:
    done = subprocess.run(["git", *arguments], capture_output=True, text=True, check=True)  # noqa: S603, S607
    return done.stdout.strip()


def answer(llm: Llm, case: Case) -> Result:
    start = perf_counter()
    try:
        findings = read_speech(llm, case.speech, load_catalog(case.catalog))
    except InvalidAnswer as error:
        return Result(ms=_since(start), error=str(error))
    items = [
        Expected(service=f.claim.service, quantity=f.claim.quantity, quote=f.claim.quote) for f in findings
    ]
    return Result(ms=_since(start), items=items)


def _since(start: float) -> int:
    return round((perf_counter() - start) * 1000)


def measure(group: str, model: str, path: Path) -> Measurement:
    """Continues a final measurement that stopped, but only on the same committed code."""
    commit = git("log", "-1", "--format=%h", "--", *MEASURED)
    done = Measurement(model=MODELS[model], commit=commit, rounds=[{} for _ in range(ROUNDS[group])])
    if group == "final":
        if path.exists():
            done = Measurement.model_validate_json(path.read_text())
        if git("status", "--porcelain", "--", *MEASURED):
            raise SystemExit(
                "Commit the instructions, the cases and the metrics before the final measurement."
            )
        if done.commit != commit:
            raise SystemExit(f"This measurement began at {done.commit}, and the code is now at {commit}.")
    llm = Twice(Plan(MODELS[model]))
    cases = [case for case in load_cases() if case.set == group]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        for results in done.rounds:
            pending = [case for case in cases if case.id not in results]
            for case, result in zip(pending, pool.map(lambda case: answer(llm, case), pending), strict=True):
                results[case.id] = result
                path.write_text(done.model_dump_json(indent=2) + "\n")
    return done


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("set", choices=tuple(ROUNDS))
    parser.add_argument("model", choices=tuple(MODELS))
    options = parser.parse_args()
    RESULTS.mkdir(exist_ok=True)
    done = measure(options.set, options.model, RESULTS / f"{options.set}-{options.model}.json")
    print("\n".join(describe(load_cases(), done.rounds)))


if __name__ == "__main__":
    main()
