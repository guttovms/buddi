from decimal import Decimal

from evals.cases import HERE, Case, Expected, load_cases
from evals.metrics import Result, Score, describe, score, summary
from evals.report import report

CASES = {case.id: case for case in load_cases()}
CASE = CASES["direct-01"]  # S1 80, S3 30


def item(service: str | None, quantity: int | None, quote: str) -> Expected:
    return Expected(service=service, quantity=None if quantity is None else Decimal(quantity), quote=quote)


def points(*items: Expected, case: Case = CASE) -> Score:
    return score(case, Result(ms=1, items=list(items)))


def test_the_expected_answer_is_perfect_in_every_case() -> None:
    results = {case.id: Result(ms=1000, items=list(case.expected)) for case in CASES.values()}

    assert all(score(case, results[case.id]).perfect for case in CASES.values())
    assert summary(CASES.values(), results)["Speeches fully right"] == "40 of 40"


def test_a_wrong_item_is_missed_extra_and_would_enter() -> None:
    wrong = points(item("S1", 80, "parede, 80 metros"), item("S6", 30, "massa corrida em 30 metros"))

    assert wrong == Score(right=1, missed=1, extra=1, blocked=0, entered_wrong=1)


def test_a_blocked_item_is_not_right_even_with_the_right_number() -> None:
    blocked = points(item("S1", 80, "parede com 80 metros"), item("S3", 30, "massa corrida em 30 metros"))

    assert blocked == Score(right=1, missed=1, extra=0, blocked=1, entered_wrong=0)


def test_an_extra_item_without_quantity_waits_for_a_person() -> None:
    extra = points(*CASE.expected, item("S4", None, "Rafael"))

    assert extra == Score(right=2, missed=0, extra=1, blocked=0, entered_wrong=0)
    assert not extra.perfect


def test_no_answer_misses_everything() -> None:
    assert score(CASE, Result(ms=1, error="format")).missed == 2


def test_the_report_shows_the_round_that_failed() -> None:
    right = Result(ms=1, items=list(CASE.expected))
    wrong = Result(ms=1, items=[CASE.expected[0]])

    lines = describe(CASES.values(), [{CASE.id: right}, {CASE.id: wrong}])

    assert "| Speeches fully right | 1 of 1 | 0 of 1 |" in lines
    assert lines[-2:] == ["  - Expected: S1 × 80, S3 × 30", "  - Round 2: S1 × 80"]


def test_the_published_report_matches_the_stored_answers() -> None:
    assert (HERE / "RESULTS.md").read_text() == report()
