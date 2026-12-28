# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Buddi turns what a tradesperson says into a quote that the customer approves through a link. It is a portfolio project in Python, rebuilt from a Next.js and Supabase version that is only in the history of `main`. Code, commits and README are in English; screens, URLs and the documents in `docs/superpowers` are in pt-BR.

The design is in `docs/superpowers/specs`, and each stage has a plan in `docs/superpowers/plans`. The current stage has no screens or routes yet: the tests are the only way to run the code.

## Commands

```bash
uv sync
uv run pytest                                   # needs Docker running
uv run pytest tests/core                        # rules only, without Docker
uv run pytest tests/test_quotes.py -k revision  # part of one file
uv run ruff format && uv run ruff check && uv run mypy
```

Migration commands need `DATABASE_URL` (`postgresql+psycopg://...`), in the environment or in `.env`:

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

## Tests

- They run on a real PostgreSQL started by Testcontainers. Tables are emptied after each test that uses `db` or `sessions`.
- A new function in `catalog` or `quotes` that receives `account_id` must be added to `tests/test_isolation.py`. A test fails until it is.
- `tests/test_concurrency.py` needs separate transactions, so it uses `sessions` and not `db`.
- Warnings are errors.

## Traps

- The project is not installed as a package (`package = false`), and `buddi/` stays at the root on purpose. On the Mac used for development, files inside `.venv` get the hidden flag seconds after they are created, and Python skips hidden `.pth` files, so an editable install stops importing.
- Python stays on 3.14 while `onnxruntime`, needed for local transcription, has no build for 3.15.
- Nothing limits password attempts yet. That is required before this goes on the internet.
