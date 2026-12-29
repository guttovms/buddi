# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Ditou turns what a tradesperson says into a quote that the customer approves through a link. It is a portfolio project in Python, rebuilt from a Next.js and Supabase version that is only in the history of `main`. Code, commits and README are in English; screens, URLs and the documents in `docs/superpowers` are in pt-BR.

The design is in `docs/superpowers/specs`, and each stage has a plan in `docs/superpowers/plans`. The project was called Buddi until the last stage, and the older documents and commits still say so.

## Commands

```bash
uv sync
docker compose up -d --wait                     # the database of `.env.example`
uv run python -m ditou.demo                     # demonstration account and quotes
uv run python -m ditou                          # http://localhost:8000, applies the migrations
uv run pytest                                   # needs Docker running
uv run pytest tests/core                        # rules only, without Docker
uv run pytest tests/test_quotes.py -k revision  # part of one file
uv run ruff format && uv run ruff check && uv run mypy
uv run python -m ditou.listening                # downloads the model that hears recordings
uv run python -m evals.run tuning sonnet        # calls the LLM; `final` only runs on committed code
uv run python -m evals.listen small             # the same for the recordings in evals/recordings, not in git
uv run python -m evals.report                   # rewrites evals/RESULTS.md from the stored answers
```

Copy `.env.example` to `.env` first. Migration commands read it too:

```bash
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "what changes"
uv run alembic check                            # do the migrations match the models?
```

## Architecture

`ditou/core` has the rules in plain Python: which change is allowed in each status, when a quote expires, how a line is rounded. `accounts`, `catalog` and `quotes` are modules of functions on top of `models.py`.

These functions follow the same contract:

- They receive the database session, the account id and, when time matters, `now`. They never read the clock.
- They flush and never commit. The caller opens the transaction with `with sessions.begin() as db`, so a whole operation is saved or nothing is.
- What belongs to another account raises `NotFound`, the same as an id that does not exist. Composite foreign keys that include `account_id` make the database refuse such links too.
- Input is a Pydantic model. Money is an integer number of cents, and totals are always calculated on the server.

### Quotes

- Status goes draft → sent → approved or declined. Revising a sent, approved or declined quote opens a new draft version and keeps the old one untouched, under the same link.
- `Status` is what is stored. `Situation` is what people see and adds `expired`, which is calculated and never stored.
- Every change goes through `_lock`, which holds the row and reads it again. Both parts matter: without either one, two people acting at the same instant can both succeed.
- Changes made from a page carry what the person saw: `answer` receives the version and `revise` receives the status. A mismatch raises `Refused(Reason.CHANGED)`.
- Repeating the same answer is accepted and records nothing new.
- `customer_view` returns no version while a revision is open. Hiding the values is its job, not the template's.
- Quote numbers come from `account.last_quote_number`, in the same transaction, so each account starts at 1 and has no gaps.

### From speech to draft

`listening` (sound to text) → `reading` (text to services, by the LLM) → `core/speech.py` (check by code) → `drafting` (lines to review) → `web/talking.py`.

- The model never receives prices, and it returns only a service code, a quantity and the exact passage. Prices come from the catalog.
- `check` does not understand meaning. A number that was misheard is in the text and passes, so the transcription is shown before it becomes a draft.
- A `Suggestion` in doubt comes without the part in doubt. The form already refuses empty fields, and that is what holds the item.
- `llm.py` has two providers behind `Llm`: `Plan` runs `claude` without tools, and `Api` uses the SDK. `InvalidAnswer` is asked again once, and `Unavailable` is not.
- The routes in `talking.py` open their own short transactions, so none stays open while a model works.
- `limits.take` counts in one database operation. Drafts and recordings have a limit for each account and another for all of them, in `Settings`, because anyone can create an account.
- What people say is never stored or logged. `InvalidAnswer` can carry it, so its message stays out of the log.
- Expected answers in `evals/cases` were approved before the instructions existed. When a model fails, change the instructions and never the answer. Do not adjust anything by looking at the `final` cases.

### Web

`ditou/web` only translates: a route reads the form, calls `accounts`, `catalog` or `quotes`, and returns a page or a redirect. Rules never live in a route or in a template.

- `Db` uses `scope="function"`, so the transaction ends before the response leaves. The FastAPI default ends it after, and a failed save would look like a success.
- Routes that need a session take `Me`. Public paths are listed in `PUBLIC` in `tests/web/test_app.py`, and a test tries every other route without a session.
- Forms arrive raw through `Form` and are validated by `forms.read`, which gives sentences in Portuguese. An invalid form goes back filled in, with status 422.
- The quote form has no JavaScript. Each button submits it with `do` (`save`, `add`, `blank`, `remove:N`, `total`), and only `save` marks problems. The first button must be `save`, because Enter presses the first one.
- Actions end in a redirect with `?aviso=`, a key of `NOTICES` in `pages.py`.
- The Content Security Policy blocks inline scripts and styles and anything from another site.
- The access log writes the route pattern, never the path, because the path has the code of the customer's link. Uvicorn's own access log is off for the same reason.
- In Jinja, use `problems.get("items")` and `version["items"]`. A name such as `items` or `values` finds the method of the dictionary when the key is missing.
- Styles are plain CSS in `assets/app.css`, in the visual pattern of the author's Contesta and Confirmou: greys only, light and dark. Icons are symbols in `assets/icons.svg`, from Lucide.

## Tests

- They run on a real PostgreSQL started by Testcontainers. Tables are emptied after each test that uses `db` or `sessions`.
- A new function in `catalog` or `quotes` that receives `account_id` must be added to `tests/test_isolation.py`. A test fails until it is.
- `tests/test_concurrency.py` needs separate transactions, so it uses `sessions` and not `db`.
- Warnings are errors.
- No test calls an LLM or loads a speech model. `tests/factories.py` has `Model`, which plays one.
- `RESULTS.md` must be equal to what `evals.report` writes, and a test checks it.

## Traps

- The project is not installed as a package (`package = false`), and `ditou/` stays at the root on purpose. On the Mac used for development, files inside `.venv` get the hidden flag seconds after they are created, and Python skips hidden `.pth` files, so an editable install stops importing.
- Python stays on 3.14 while `onnxruntime`, needed for local transcription, has no build for 3.15.
- On the same Mac, iCloud Drive copies files as `name 2.py` when many change at once, such as when changing branches. Git ignores them, but pytest still runs them.
- `faster-whisper` 1.2.1 cannot open files with the current PyAV, so `listening.decode` does it.
- Someone who knows an email can lock its owner out for 15 minutes, because `limits` counts wrong passwords by email and not by network address.
