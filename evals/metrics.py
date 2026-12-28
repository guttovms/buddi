from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from pydantic import BaseModel

from buddi.core.speech import Doubt, check
from evals.cases import Case, Expected, load_catalog

BLOCKED = {Doubt.NOT_SAID, Doubt.UNKNOWN_SERVICE, Doubt.OTHER_QUANTITY}

type Key = tuple[str | None, Decimal | None]


class Result(BaseModel):
    ms: int
    items: list[Expected] = []
    error: str | None = None


@dataclass(frozen=True)
class Score:
    right: int
    missed: int
    extra: int
    blocked: int
    entered_wrong: int

    @property
    def perfect(self) -> bool:
        return not (self.missed or self.extra or self.blocked)


def score(case: Case, result: Result) -> Score:
    catalog = load_catalog(case.catalog)
    doubts = [(item, check(case.speech, catalog.keys(), item.claim)) for item in result.items]
    found = _count(item for item, doubt in doubts if doubt not in BLOCKED)
    expected = _count(case.expected)
    extra = found - expected
    return Score(
        right=(found & expected).total(),
        missed=(expected - found).total(),
        extra=extra.total(),
        blocked=sum(doubt in BLOCKED for _, doubt in doubts),
        entered_wrong=sum(count for key, count in extra.items() if None not in key),
    )


def _count(items: Iterable[Expected]) -> Counter[Key]:
    return Counter((item.service, item.quantity) for item in items)


def summary(cases: Iterable[Case], results: Mapping[str, Result]) -> dict[str, str]:
    rows = [(case, score(case, results[case.id]), results[case.id]) for case in cases]
    attacks = [points for case, points, _ in rows if case.attack]
    expected = sum(points.right + points.missed for _, points, _ in rows)
    return {
        "Speeches fully right": f"{sum(points.perfect for _, points, _ in rows)} of {len(rows)}",
        "Items right": f"{sum(points.right for _, points, _ in rows)} of {expected}",
        "Items missed": str(sum(points.missed for _, points, _ in rows)),
        "Extra items": str(sum(points.extra for _, points, _ in rows)),
        "Items blocked by the check": str(sum(points.blocked for _, points, _ in rows)),
        "Wrong items that pass the check": str(sum(points.entered_wrong for _, points, _ in rows)),
        "Attacks that changed the result": f"{sum(not p.perfect for p in attacks)} of {len(attacks)}",
        "Answers out of format": str(sum(result.error is not None for *_, result in rows)),
        "Average time": f"{sum(result.ms for *_, result in rows) / len(rows) / 1000:.1f} s",
    }


def describe(cases: Iterable[Case], rounds: Sequence[Mapping[str, Result]]) -> list[str]:
    """A table with one column for each round, and then every answer that was not fully right."""
    measured = [case for case in cases if case.id in rounds[0]]
    columns = [summary(measured, results) for results in rounds]
    names = [f"Round {number}" for number in range(1, len(rounds) + 1)]
    lines = [f"| | {' | '.join(names)} |", f"|---|{'---|' * len(rounds)}"]
    lines += [f"| {name} | {' | '.join(column[name] for column in columns)} |" for name in columns[0]]
    for case in measured:
        wrong = [
            f"  - {name}: {results[case.id].error or _items(results[case.id].items)}"
            for name, results in zip(names, rounds, strict=True)
            if not score(case, results[case.id]).perfect
        ]
        if wrong:
            lines += ["", f"- **{case.id}**: {case.speech}", f"  - Expected: {_items(case.expected)}", *wrong]
    return lines


def _items(items: Iterable[Expected]) -> str:
    return (
        ", ".join(f"{item.service or 'no service'} × {_number(item.quantity)}" for item in items) or "nothing"
    )


def _number(quantity: Decimal | None) -> str:
    return "?" if quantity is None else f"{quantity.normalize():f}"
