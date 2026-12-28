# Buddi

Turns what a tradesperson says into a quote that the customer can approve on a phone.

**This version is being rebuilt in Python.** The first one, in Next.js and Supabase, is in the history of `main`. The design and the plans are in `docs/superpowers`, in Portuguese.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Docker running.

```bash
cp .env.example .env
docker compose up -d --wait
uv sync
uv run python -m buddi.demo   # a fictional business, with a quote in every situation
uv run python -m buddi        # http://localhost:8000
```

The demonstration account is `demo@example.com`, with the password `demonstracao`. The screens are in Portuguese.

## Run the tests

```bash
uv run pytest
```

They start their own PostgreSQL in Docker and do not touch the one above.
