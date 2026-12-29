import json
import os
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, Protocol

import anthropic
from pydantic import BaseModel, ValidationError

from ditou.settings import Settings

MODELS = {"sonnet": "claude-sonnet-5-6", "haiku": "claude-haiku-5-5"}
EFFORT: Final = "low"
TIMEOUT = 120


class LlmError(Exception):
    pass


class InvalidAnswer(LlmError):
    """The model answered, but not in the format. Asking again can work."""


class Unavailable(LlmError):
    """There was no answer, after the retries of the provider itself."""


class Llm(Protocol):
    def ask[T: BaseModel](self, answer: type[T], instructions: str, content: str) -> T: ...


type Run = Callable[[Sequence[str], str], str]


def run_claude(arguments: Sequence[str], content: str) -> str:
    # With an API key in the environment, Claude Code would charge it instead of using the plan.
    environment = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("ANTHROPIC_", "CLAUDE_CODE_USE_"))
    }
    try:
        # What people say goes through the standard input, never through the command.
        done = subprocess.run(  # noqa: S603
            ["claude", *arguments],  # noqa: S607
            input=content,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            cwd=tempfile.gettempdir(),
            env=environment,
            check=False,
        )
    except FileNotFoundError:
        raise Unavailable("Claude Code is missing: install it and log in, or use the API") from None
    except subprocess.TimeoutExpired:
        raise Unavailable("Claude Code took too long") from None
    if not done.stdout.strip():
        raise Unavailable(f"Claude Code ended with {done.returncode}: {done.stderr.strip()[:300]}")
    return done.stdout


@dataclass(frozen=True)
class Plan:
    """Claude Code, signed in to a plan, without tools, personal settings or a saved session."""

    model: str
    run: Run = run_claude

    def ask[T: BaseModel](self, answer: type[T], instructions: str, content: str) -> T:
        arguments = [
            "--print",
            *("--output-format", "json"),
            *("--model", self.model),
            *("--effort", EFFORT),
            *("--tools", ""),
            "--strict-mcp-config",
            *("--mcp-config", '{"mcpServers":{}}'),
            "--disable-slash-commands",
            *("--setting-sources", ""),
            "--no-session-persistence",
            *("--system-prompt", instructions),
            *("--json-schema", json.dumps(answer.model_json_schema())),
        ]
        output = self.run(arguments, content)
        try:
            body = json.loads(output)
        except json.JSONDecodeError:
            raise Unavailable("Claude Code did not answer in JSON") from None
        if body.get("subtype") == "error_max_structured_output_retries":
            raise InvalidAnswer("Claude Code could not follow the format")
        if body.get("is_error"):
            raise Unavailable(f"Claude Code: {body.get('result') or body.get('subtype')}")
        try:
            return answer.model_validate(body.get("structured_output"))
        except ValidationError as error:
            raise InvalidAnswer(str(error)) from None


@dataclass(frozen=True)
class Api:
    model: str
    client: anthropic.Anthropic

    def ask[T: BaseModel](self, answer: type[T], instructions: str, content: str) -> T:
        try:
            response = self.client.messages.parse(
                model=self.model,
                max_tokens=16_000,
                system=instructions,
                messages=[{"role": "user", "content": content}],
                output_config={"effort": EFFORT},
                output_format=answer,
                timeout=TIMEOUT,
            )
        except (anthropic.APIError, TypeError) as error:
            # Without any credential, the client raises TypeError.
            raise Unavailable(f"Anthropic API: {error}") from None
        except ValueError as error:
            raise InvalidAnswer(str(error)) from None
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise InvalidAnswer(f"the answer stopped with {response.stop_reason}")
        return response.parsed_output


@dataclass(frozen=True)
class Twice:
    llm: Llm

    def ask[T: BaseModel](self, answer: type[T], instructions: str, content: str) -> T:
        try:
            return self.llm.ask(answer, instructions, content)
        except InvalidAnswer:
            return self.llm.ask(answer, instructions, content)


def connect(settings: Settings) -> Llm:
    model = MODELS[settings.llm_model]
    if settings.llm_provider == "plan":
        return Twice(Plan(model))
    key = settings.anthropic_api_key
    return Twice(Api(model, anthropic.Anthropic(api_key=key.get_secret_value() if key else None)))
