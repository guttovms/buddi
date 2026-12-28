from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from buddi import accounts
from buddi.accounts import BusinessData, InvalidLogo
from buddi.models import Account
from tests.factories import new_account

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"0" * 20


@pytest.fixture
def account_id(db: Session) -> UUID:
    return new_account(db).id


def test_changes_the_business(db: Session, account_id: UUID) -> None:
    accounts.change_business(
        db, account_id, BusinessData(business_name="Souza Elétrica", phone="(48) 99999-0000", city="Palhoça")
    )

    account = db.get_one(Account, account_id)
    assert (account.business_name, account.phone, account.city) == (
        "Souza Elétrica",
        "(48) 99999-0000",
        "Palhoça",
    )


@pytest.mark.parametrize(
    ("content", "kind"),
    [(PNG, "image/png"), (b"\xff\xd8\xff\xe0" + b"0" * 20, "image/jpeg"), (WEBP, "image/webp")],
)
def test_the_content_tells_the_kind_of_logo(db: Session, account_id: UUID, content: bytes, kind: str) -> None:
    accounts.change_logo(db, account_id, content)

    logo = accounts.read_logo(db, account_id)
    assert logo
    assert (logo.kind, logo.content) == (kind, content)


@pytest.mark.parametrize(
    "content", [b"", b"<svg onload='alert(1)'/>", b"<html>", PNG + b"0" * accounts.LOGO_LIMIT]
)
def test_refuses_what_is_not_a_small_image(db: Session, account_id: UUID, content: bytes) -> None:
    with pytest.raises(InvalidLogo):
        accounts.change_logo(db, account_id, content)
    assert accounts.read_logo(db, account_id) is None


def test_a_new_logo_replaces_the_old_one(db: Session, account_id: UUID) -> None:
    accounts.change_logo(db, account_id, PNG)
    accounts.change_logo(db, account_id, WEBP)
    logo = accounts.read_logo(db, account_id)
    assert logo
    assert logo.kind == "image/webp"

    accounts.remove_logo(db, account_id)
    assert accounts.read_logo(db, account_id) is None
