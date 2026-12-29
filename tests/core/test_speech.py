from decimal import Decimal

import pytest

from buddi.core.speech import Claim, Doubt, check, numbers_in

SERVICES = {"S1", "S2"}


@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        ("80 metros", ["80"]),
        ("80m² de parede", ["80"]),
        ("12,5 metros e 1.200 metros", ["12.5", "1200"]),
        ("oitenta metros", ["80"]),
        ("Vinte e cinco", ["25"]),
        ("cento e quarenta e dois", ["142"]),
        ("mil e duzentos", ["1200"]),
        ("dois mil trezentos e dez", ["2310"]),
        ("2 mil metros", ["2000"]),
        ("mil", ["1000"]),
        ("trinta e dois vírgula sete", ["32.7"]),
        ("doze vírgula setenta e cinco", ["12.75"]),
        ("doze e meio", ["12.5"]),
        ("12 e meio", ["12.5"]),
        ("três diárias e meia", ["3", "3.5"]),
        ("dezoito metros e meio", ["18", "18.5"]),
        ("meia diária", ["0.5"]),
        ("meia dúzia de tomadas", ["6"]),
        ("uma dúzia", ["12"]),
        ("duas dúzias e meia", ["30"]),
        ("trinta na sala e vinte no quarto", ["30", "20"]),
        ("oitenta, não, noventa", ["80", "90"]),
        ("vinte, trinta", ["20", "30"]),
        ("vinte trinta", ["20", "30"]),
        ("a parede e o teto", []),
        ("no meio da sala", []),
        ("sessão e treino", []),
    ],
)
def test_finds_the_numbers_that_were_said(text: str, numbers: list[str]) -> None:
    assert numbers_in(text) == {Decimal(number) for number in numbers}


SPEECH = "Pintura de parede, oitenta  metros.\nE trocar a fechadura."


@pytest.mark.parametrize(
    ("claim", "doubt"),
    [
        (Claim("S1", Decimal(80), "pintura de parede, oitenta metros"), None),
        (Claim("S1", Decimal("80.00"), "Oitenta Metros"), None),
        (Claim("S1", Decimal(80), "parede, 80 metros"), Doubt.NOT_SAID),
        (Claim("S1", Decimal(80), " "), Doubt.NOT_SAID),
        (Claim("S9", Decimal(80), "oitenta metros"), Doubt.UNKNOWN_SERVICE),
        (Claim(None, None, "trocar a fechadura"), Doubt.NOT_IN_CATALOG),
        (Claim(None, Decimal(1), "trocar a fechadura"), Doubt.OTHER_QUANTITY),
        (Claim("S1", None, "Pintura de parede"), Doubt.NO_QUANTITY),
        (Claim("S1", Decimal(90), "Pintura de parede, oitenta metros"), Doubt.OTHER_QUANTITY),
        (Claim("S1", Decimal(80), "Pintura de parede"), Doubt.OTHER_QUANTITY),
    ],
)
def test_an_item_enters_only_when_the_speech_proves_it(claim: Claim, doubt: Doubt | None) -> None:
    assert check(SPEECH, SERVICES, claim) is doubt
