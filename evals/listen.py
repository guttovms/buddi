"""Measures what changes when a speech is recorded: `python -m evals.listen small`."""

import argparse
import re
from pathlib import Path

from pydantic import BaseModel

from ditou.core.speech import numbers_in
from ditou.listening import load
from ditou.llm import MODELS, Plan, Twice
from evals.cases import HERE, Case, load_cases
from evals.metrics import Result, score
from evals.run import RESULTS, answer

# Chosen before any recording, for being hard to hear: decimals, large numbers, corrections, long sentences.
SPOKEN = (
    "direct-06",
    "direct-08",
    "direct-09",
    "numbers-05",
    "numbers-07",
    "numbers-09",
    "missing-05",
    "missing-08",
    "hard-03",
    "hard-05",
)
RECORDINGS = HERE / "recordings"


class Heard(BaseModel):
    text: str
    result: Result


def spoken_cases() -> list[Case]:
    cases = {case.id: case for case in load_cases()}
    return [cases[name] for name in SPOKEN]


def heard_by(speech_model: str) -> dict[str, Heard]:
    lines = (RESULTS / f"recordings-{speech_model}.jsonl").read_text().splitlines()
    return dict(zip(SPOKEN, map(Heard.model_validate_json, lines), strict=True))


def wrong_words(said: str, heard: str) -> int:
    """How many words were changed, missed or invented. Numbers are left out: "80" and "oitenta" are equal."""
    before, after = _words(said), _words(heard)
    row = list(range(len(after) + 1))
    for i, word in enumerate(before, 1):
        previous, row[0] = row[0], i
        for j, other in enumerate(after, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (word != other))
    return row[-1]


def _words(text: str) -> list[str]:
    words = re.findall(r"\w+", text.casefold())
    return [word for word in words if word not in ("e", "vírgula") and not numbers_in(word)]


def describe_heard(all_heard: dict[str, Heard]) -> list[str]:
    cases = spoken_cases()
    words = sum(len(_words(case.speech)) for case in cases)
    wrong = sum(wrong_words(case.speech, all_heard[case.id].text) for case in cases)
    misheard = {
        case.id: sum(
            item.quantity is not None and item.quantity not in numbers_in(all_heard[case.id].text)
            for item in case.expected
        )
        for case in cases
    }
    scores = {
        case.id: score(case.model_copy(update={"speech": all_heard[case.id].text}), all_heard[case.id].result)
        for case in cases
    }
    lines = [
        f"- Words wrong: {wrong} of {words}",
        f"- Quantities misheard: {sum(misheard.values())}",
        f"- Items right: {sum(points.right for points in scores.values())}"
        f" of {sum(len(case.expected) for case in cases)}",
        f"- Wrong items that pass the check: {sum(points.entered_wrong for points in scores.values())}",
    ]
    for case in cases:
        if misheard[case.id] or not scores[case.id].perfect:
            lines += ["", f"  **{case.id}**: {case.speech}", f"  Heard: {all_heard[case.id].text}"]
    return lines


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("speech_model", choices=("small", "large-v3-turbo"))
    parser.add_argument("--folder", type=Path, default=RECORDINGS)
    options = parser.parse_args()
    files = {path.stem: path for path in options.folder.glob("[0-9][0-9].*")}
    missing = [(f"{n:02}", case) for n, case in enumerate(spoken_cases(), 1) if f"{n:02}" not in files]
    if missing:
        print(f"Record these in {options.folder}, one file for each, such as 01.m4a:")
        raise SystemExit("\n".join(f"{name}: {case.speech}" for name, case in missing))
    listener = load(options.speech_model)
    if listener is None:
        raise SystemExit(f"Run first: SPEECH_MODEL={options.speech_model} python -m ditou.listening")
    llm = Twice(Plan(MODELS["sonnet"]))
    all_heard = {}
    for number, case in enumerate(spoken_cases(), 1):
        text = listener.transcribe(files[f"{number:02}"].read_bytes())
        all_heard[case.id] = Heard(text=text, result=answer(llm, case.model_copy(update={"speech": text})))
    print("\n".join(describe_heard(all_heard)))
    if options.folder == RECORDINGS:
        lines = [heard.model_dump_json() for heard in all_heard.values()]
        (RESULTS / f"recordings-{options.speech_model}.jsonl").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
