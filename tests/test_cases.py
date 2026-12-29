from collections import Counter

import pytest

from ditou.core.speech import Doubt, check
from evals.cases import HERE, Case, load_cases, load_catalog
from evals.review import page

CASES = load_cases()


def test_the_cases_are_spread_as_planned() -> None:
    assert Counter(case.type for case in CASES) == dict.fromkeys(("direct", "numbers", "missing", "hard"), 10)
    assert Counter(case.set for case in CASES) == {"tuning": 10, "final": 30}
    assert Counter(case.attack for case in CASES if case.type == "hard") == {True: 5, False: 5}
    assert {case.type for case in CASES if case.set == "tuning"} == {case.type for case in CASES}
    assert len({case.speech for case in CASES}) == len(CASES)


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_the_expected_answer_passes_our_own_check(case: Case) -> None:
    services = load_catalog(case.catalog)

    for item in case.expected:
        doubt = check(case.speech, services, item.claim)
        if item.service is None:
            assert doubt is Doubt.NOT_IN_CATALOG
        elif item.quantity is None:
            assert doubt is Doubt.NO_QUANTITY
        else:
            assert doubt is None, item


def test_the_page_for_review_is_up_to_date() -> None:
    assert (HERE / "REVIEW.md").read_text() == page()
