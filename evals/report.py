"""Writes RESULTS.md from the stored answers, without calling a model: `python -m evals.report`."""

from evals.cases import HERE, load_cases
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

The speeches are invented and typed, not recorded. With 30 of them, a difference of a few speeches between \
two models can be chance.
"""


def report() -> str:
    lines = [INTRODUCTION]
    for path in sorted(RESULTS.glob("final-*.json"), reverse=True):
        done = Measurement.model_validate_json(path.read_text())
        lines += [f"## {done.model}", "", f"Code at `{done.commit}`.", ""]
        lines += [*describe(load_cases(), done.rounds), ""]
    return "\n".join(lines)


if __name__ == "__main__":
    (HERE / "RESULTS.md").write_text(report())
