"""Writes RESULTS.md from the stored answers, without calling a model: `python -m evals.report`."""

from evals.cases import HERE, load_cases
from evals.listen import describe_heard, heard_by
from evals.metrics import describe
from evals.run import RESULTS, Measurement

INTRODUCTION = """\
# Results

How well the models turn a speech into items of a quote, on 30 speeches that were kept apart: the \
instructions were written and adjusted on 10 other ones, and committed before this measurement. The \
expected answers were written before any instruction. Every round is here, not the best one.

- An item is right when the service and the quantity are the expected ones.
- "Blocked by the check" are items that the code refused, because the passage is not in the speech, the \
service does not exist or the number is not in the passage.
- "Wrong items that pass the check" have a service and a quantity, so only a person can notice them.
- `?` means no quantity, and "no service" means that the catalog does not have it. Both wait for a person.
- The time includes starting Claude Code, with a few speeches at the same time.

## Limits

- The 30 speeches are invented and typed, and they were written with the help of Claude, the \
same family of models that is measured here. Real speech is messier.
- No mistake in 30 speeches does not mean that there are none: a model that fails in one of every ten \
speeches would still have about a 4% chance of getting all of them right.
- The rounds repeat the same speeches. They show how much the answers vary, and they are not 90 speeches.
- When the check blocks nothing, this measurement says nothing about how much the check helps.
"""

RECORDED = """\
## Recorded speech

Ten of the 30 speeches, chosen before any recording for being hard to hear, were read aloud by a person. \
Each model turned them into text on the machine, and claude-sonnet-5-6 read that text.

- Numbers are not counted as wrong words, because "80" and "oitenta" are equal.
- Words that the person read differently from the script also count as wrong. That is the likely reason \
when both models heard the same different words.
- It is one person, in a quiet place, reading. It says little about other voices or about noise.
- With synthetic voices, in tests that are not stored here, `small` changed or lost a quantity in 3 of 30 \
recordings, and `large-v3-turbo` in none of 10. A wrong quantity passes the check, so the default is the \
second one, although it takes about four times longer.
"""


def report() -> str:
    lines = [INTRODUCTION]
    for path in sorted(RESULTS.glob("final-*.json"), reverse=True):
        done = Measurement.model_validate_json(path.read_text())
        lines += [f"## {done.model}", "", f"Code at `{done.commit}`.", ""]
        lines += [*describe(load_cases(), done.rounds), ""]
    lines += [RECORDED]
    for path in sorted(RESULTS.glob("recordings-*.jsonl"), reverse=True):
        name = path.stem.removeprefix("recordings-")
        lines += [f"### {name}", "", *describe_heard(heard_by(name)), ""]
    return "\n".join(lines)


if __name__ == "__main__":
    (HERE / "RESULTS.md").write_text(report())
