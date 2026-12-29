import pytest

from evals.listen import Heard, describe_heard, spoken_cases, wrong_words
from evals.metrics import Result


@pytest.mark.parametrize(
    ("said", "heard", "wrong"),
    [
        ("Parede, oitenta metros.", "parede 80 metros", 0),
        ("Rodapé, trinta e dois vírgula sete metros", "Rodapé, 32,7 metros", 0),
        ("Orçamento pro Rafael", "Forçamento para o Rafael", 3),
        ("Massa corrida", "Massa", 1),
        ("Massa", "", 1),
    ],
)
def test_counts_the_words_that_were_misheard(said: str, heard: str, wrong: int) -> None:
    assert wrong_words(said, heard) == wrong


def test_a_misheard_number_is_shown() -> None:
    cases = spoken_cases()
    heard = {
        case.id: Heard(text=case.speech, result=Result(ms=1, items=list(case.expected))) for case in cases
    }
    assert describe_heard(heard)[1] == "- Quantities misheard: 0"
    assert len(describe_heard(heard)) == 4

    heard["direct-09"].text = cases[2].speech.replace("30", "13")
    lines = describe_heard(heard)
    assert lines[1] == "- Quantities misheard: 1"
    assert "Heard: Parede são 13 metros" in lines[-1]
