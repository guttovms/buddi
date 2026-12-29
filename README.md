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

## Turn a speech into a quote

Claude finds the services and the quantities in the text, and never sees a price. Code checks each item against what was said, takes the price from the catalog, and leaves empty whatever is in doubt. Nothing is saved before a person reviews it. How often the models are right, and where they fail, is in [evals/RESULTS.md](evals/RESULTS.md).

By default it calls [Claude Code](https://code.claude.com/docs), which must be installed and signed in. To use the Anthropic API, which charges per use, set `LLM_PROVIDER=api` in `.env` and sign in:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Recording needs one more download, of the model that turns sound into text on your own machine (1.6 GB):

```bash
uv run python -m buddi.listening
```

## Run the tests

```bash
uv run pytest
```

They start their own PostgreSQL in Docker and do not touch the one above. No test calls a language model.
