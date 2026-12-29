import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest
from pydantic import BaseModel

from ditou.llm import Api, InvalidAnswer, Llm, Plan, Twice, Unavailable, run_claude


class Color(BaseModel):
    name: str


def ask(llm: Llm) -> Color:
    return llm.ask(Color, "Say a color.", "now")


class Claude:
    """Plays the `claude` command, with one output for each call."""

    def __init__(self, *outputs: dict[str, Any] | str) -> None:
        self.outputs = list(outputs)
        self.calls: list[tuple[Sequence[str], str]] = []

    def __call__(self, arguments: Sequence[str], content: str) -> str:
        self.calls.append((arguments, content))
        output = self.outputs.pop(0)
        return output if isinstance(output, str) else json.dumps(output)


def test_the_plan_answers_without_tools_or_personal_settings() -> None:
    claude = Claude({"structured_output": {"name": "blue"}})

    assert ask(Plan("claude-sonnet-5-6", claude)).name == "blue"

    (arguments, content), *_ = claude.calls
    options = dict(zip(arguments, [*arguments[1:], None], strict=True))
    assert (options["--tools"], options["--setting-sources"], options["--model"]) == (
        "",
        "",
        "claude-sonnet-5-6",
    )
    assert "--no-session-persistence" in arguments
    assert "--strict-mcp-config" in arguments
    assert content == "now"


@pytest.mark.parametrize(
    ("output", "error"),
    [
        ({"structured_output": {"nome": "azul"}}, InvalidAnswer),
        ({"structured_output": None}, InvalidAnswer),
        ({"is_error": True, "subtype": "error_max_structured_output_retries"}, InvalidAnswer),
        ({"is_error": True, "result": "Please run /login"}, Unavailable),
        ("not json", Unavailable),
    ],
)
def test_the_plan_tells_a_bad_answer_from_no_answer(
    output: dict[str, Any] | str, error: type[Exception]
) -> None:
    with pytest.raises(error):
        ask(Plan("claude-sonnet-5-6", Claude(output)))


def test_the_plan_never_uses_an_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def run(command: list[str], **options: Any) -> Any:
        seen.update(options["env"], command=command[0])
        raise FileNotFoundError

    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")
    monkeypatch.setattr("subprocess.run", run)

    with pytest.raises(Unavailable, match="install it and log in"):
        run_claude([], "")
    assert seen["command"] == "claude"
    assert not {"ANTHROPIC_API_KEY", "CLAUDE_CODE_USE_BEDROCK"} & seen.keys()


def api(answer: Callable[[httpx2.Request], httpx2.Response]) -> Api:
    http = httpx2.Client(transport=httpx2.MockTransport(answer))
    return Api("claude-haiku-5-5", anthropic.Anthropic(api_key="key", http_client=http, max_retries=0))


def message(text: str, stop_reason: str = "end_turn") -> httpx2.Response:
    body = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }
    return httpx2.Response(200, json=body)


def test_the_api_receives_the_format() -> None:
    bodies = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        bodies.append(json.loads(request.content))
        return message('{"name": "blue"}')

    assert ask(api(answer)).name == "blue"
    (body,) = bodies
    assert body["system"] == "Say a color."
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["output_config"]["effort"] == "low"


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (message('{"name": "bl', "max_tokens"), InvalidAnswer),
        (message('{"name": "blue"}', "schema_enforcement_failed"), InvalidAnswer),
        (message("", "refusal"), InvalidAnswer),
        (
            httpx2.Response(401, json={"error": {"type": "authentication_error", "message": "no"}}),
            Unavailable,
        ),
    ],
)
def test_the_api_tells_a_bad_answer_from_no_answer(response: httpx2.Response, error: type[Exception]) -> None:
    with pytest.raises(error):
        ask(api(lambda _: response))


def test_the_api_without_credentials_is_unavailable(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))

    with pytest.raises(Unavailable, match="authentication"):
        ask(Api("claude-haiku-5-5", anthropic.Anthropic()))


def test_asks_again_only_after_a_bad_answer() -> None:
    bad: dict[str, Any] = {"structured_output": {}}
    good = {"structured_output": {"name": "blue"}}

    assert ask(Twice(Plan("m", Claude(bad, good)))).name == "blue"
    with pytest.raises(InvalidAnswer):
        ask(Twice(Plan("m", Claude(bad, bad, good))))
    with pytest.raises(Unavailable):
        ask(Twice(Plan("m", Claude("not json", good))))
