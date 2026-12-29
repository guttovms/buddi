from fastapi.testclient import TestClient

from buddi.accounts import LOGIN_ATTEMPTS

ANA = {"business_name": "Ana Pinturas", "email": "ana@example.com", "password": "uma senha longa"}


def test_signs_up_leaves_and_comes_back(visitor: TestClient) -> None:
    signed_up = visitor.post("/criar-conta", data=ANA)
    cookie = signed_up.headers["set-cookie"].lower()
    assert signed_up.headers["location"] == "/orcamentos"
    assert all(rule in cookie for rule in ("httponly", "samesite=lax", "secure"))
    assert visitor.get("/orcamentos").status_code == 200

    visitor.post("/sair")
    assert visitor.get("/orcamentos").headers["location"] == "/entrar"

    assert visitor.post("/entrar", data=ANA).headers["location"] == "/orcamentos"
    assert visitor.get("/orcamentos").status_code == 200


def test_explains_what_is_wrong_and_keeps_what_was_typed(visitor: TestClient) -> None:
    response = visitor.post("/criar-conta", data={"business_name": "", "email": "ana", "password": "curta"})

    assert response.status_code == 422
    for sentence in ("Preencha este campo.", "Escreva um e-mail válido.", "Use ao menos 10 caracteres."):
        assert sentence in response.text
    assert 'value="ana"' in response.text
    assert "curta" not in response.text


def test_an_email_has_one_account(visitor: TestClient) -> None:
    visitor.post("/criar-conta", data=ANA)

    assert "Já existe uma conta" in visitor.post("/criar-conta", data=ANA).text


def test_wrong_password_and_unknown_email_look_the_same(visitor: TestClient) -> None:
    visitor.post("/criar-conta", data=ANA)
    visitor.post("/sair")

    wrong = visitor.post("/entrar", data={"email": ANA["email"], "password": "outra senha"})
    unknown = visitor.post("/entrar", data={"email": "bia@example.com", "password": "outra senha"})

    assert wrong.status_code == unknown.status_code == 422
    assert wrong.text.replace(ANA["email"], "") == unknown.text.replace("bia@example.com", "")


def test_too_many_wrong_passwords_are_refused_and_counted(visitor: TestClient) -> None:
    wrong = {"email": "nobody@example.com", "password": "wrong password"}

    codes = [visitor.post("/entrar", data=wrong).status_code for _ in range(LOGIN_ATTEMPTS + 1)]

    assert codes == [422] * LOGIN_ATTEMPTS + [429]
    assert "Espere 15 minutos" in visitor.post("/entrar", data=wrong).text
