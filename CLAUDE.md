# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Buddi turns what a tradesperson says into a quote that the customer approves through a link. It is a portfolio project in Python, rebuilt from a Next.js and Supabase version that is only in the history of `main`. Code, commits and README are in English; screens, URLs and the documents in `docs/superpowers` are in pt-BR.

The design is in `docs/superpowers/specs`, and each stage has a plan in `docs/superpowers/plans`. Quotes from speech, with an LLM, are the next stage and do not exist yet.

## Commands

```bash
uv sync
docker compose up -d --wait                     # the database of `.env.example`
uv run python -m buddi.demo                     # demonstration account and quotes
uv run python -m buddi                          # http://localhost:8000, applies the migrations
uv run pytest                                   # needs Docker running
uv run pytest tests/core                        # rules only, without Docker
uv run pytest tests/test_quotes.py -k revision  # part of one file
uv run ruff format && uv run ruff check && uv run mypy
```

Copy `.env.example` to `.env` first. Migration commands read it too:

```bash
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "what changes"
uv run alembic check                            # do the migrations match the models?
```

## Architecture

`buddi/core` has the rules in plain Python: which change is allowed in each status, when a quote expires, how a line is rounded. `accounts`, `catalog` and `quotes` are modules of functions on top of `models.py`.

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

### Web

`buddi/web` only translates: a route reads the form, calls `accounts`, `catalog` or `quotes`, and returns a page or a redirect. Rules never live in a route or in a template.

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

## Traps

- The project is not installed as a package (`package = false`), and `buddi/` stays at the root on purpose. On the Mac used for development, files inside `.venv` get the hidden flag seconds after they are created, and Python skips hidden `.pth` files, so an editable install stops importing.
- Python stays on 3.14 while `onnxruntime`, needed for local transcription, has no build for 3.15.
- Nothing limits password attempts yet. That is required before this goes on the internet.
