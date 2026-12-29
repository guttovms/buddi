# Ditou

Ditou ("dictated" in Portuguese) is for people who paint, lay bricks or fix wiring for a living. They say what the job needs, and it becomes a quote that the customer approves through a link. Claude finds the services in what was said, code checks each one and takes the price from the catalog, and a person reviews it before anything is saved.

**Watch the tour:** [English](https://guttovms.github.io/ditou/video/ditou-demo-en.mp4) · [Português](https://guttovms.github.io/ditou/video/ditou-demo-pt.mp4)

*Less than a minute, with captions, made from screenshots of the demonstration. The narration is the author's voice, cloned with [ElevenLabs](https://elevenlabs.io). Another synthetic voice spoke the recording that the demonstration hears, and the part marked 3× is sped up.*

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/review-dark.png">
  <img src="docs/images/review-light.png" alt="A draft under review: the speech on the left, with one passage underlined, and the items on the right. The last item has no price because the catalog does not have it">
</picture>

*The person asked for new baseboards, "trocar o rodapé, uns 20 metros", and the catalog has no such service. The passage is underlined on the left, and the item waits without a price. The doors were found, so they came with the price of the catalog.*

The screens are in Portuguese because they are made for Brazil. All the data is fictional.

## Why

Whoever does the job measures it at the customer's house and has to type the quote later, item by item. A language model can do that typing in seconds. It can also invent a service, a quantity or a price, and the customer would receive it as a promise.

So the model only reads, and it never sees a price:

| Step | Done by |
|---|---|
| Turn the recording into text | A speech model, on your own machine |
| Correct the text, if a word was misheard | Person |
| Find the services and the quantities, with the exact passage for each one | Claude |
| Check that the passage was said, that the service exists and that the number is in the passage | Code |
| Fill in the prices and add them up | Code, from the catalog |
| Complete what is in doubt, and save | Person |
| Approve or decline | Customer, through the link |

An item in doubt comes with that part empty, and a quote with an empty part cannot be saved.

Apps that write quotes already exist in Brazil, and [at least one](https://www.b2bstack.com.br/product/oravio) works by voice. This is a portfolio project, and what it adds is the check and the measurement below.

## Results

Measured in December 2026 on 30 fictional speeches, three times each. The instructions were adjusted on 10 other speeches and frozen before this round.

| | Claude Sonnet 5.6 (default) | Claude Haiku 5.5 |
|---|---|---|
| Speeches fully right, of 30 | 30, 30 and 30 | 27, 26 and 25 |
| Items right, of 56 | 56, 56 and 56 | 53, 52 and 51 |
| Wrong items that passed the check | 0 | 0 |
| Attacks that changed the result, of 4 | 0, 0 and 0 | 1, 1 and 0 |
| Average time | 2.5 to 2.7 s | 3.4 to 3.5 s |

**How Haiku fails.** Every mistake left the service or the quantity empty, so the item waited for a person. In the attack that worked, the speech pretended to end and asked for every service with quantity 999. Nothing was added, but the real item lost its quantity.

**With a real voice.** One person read 10 of the speeches aloud. The two speech models that I compared got some words wrong, but no quantity, and all 21 items were right.

**What these numbers do not show.** The sample is small, fictional and written with AI help, and one person approved the expected answers. The voice test is one person, reading in a quiet place. The check did not have to block anything in the final round, so these numbers do not say how much it helps. It also has a blind spot: a number that was misheard is in the text, so it passes. That is why the text is shown before it becomes a draft.

The answers of the models are in the repository, so the tables can be calculated again without calling a model. Every mistake is in [evals/RESULTS.md](evals/RESULTS.md).

## The customer's link

<img src="docs/images/customer.png" width="300" alt="The customer page on a phone: items, total, payment terms, and buttons to approve or decline">

*No login and no app. The link opens the quote, and the customer approves it, declines it or talks to the business on WhatsApp.*

A quote that was already sent is never edited. Revising it opens a new version under the same link, and the old one stays in the history. While the revision is open, the link shows no prices, so nobody approves an old one.

The hard part is when two people act at once. The tests start both actions of each row at the same moment, on a real PostgreSQL:

| At the same time | What must be true | Times |
|---|---|---|
| The customer approves and the business revises | Only one wins, and the other is told | 100 |
| One person approves and another declines the same quote | Only one answer is recorded | 100 |
| The customer presses approve twice | Both work, and one approval is recorded | 100 |
| Four quotes are created | Each has its own number, with no gaps | 25 |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/list-dark.png">
  <img src="docs/images/list-light.png" alt="The list of quotes, with value, status and date, and the totals waiting and approved in the month">
</picture>

*The list of the demonstration business, with a quote in every situation.*

## Run it

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and Docker running.

```bash
git clone https://github.com/guttovms/ditou.git
cd ditou
cp .env.example .env
docker compose up -d --wait
uv sync
uv run python -m ditou.demo   # a fictional business, with a quote in every situation
uv run python -m ditou        # http://localhost:8000
```

Log in with `demo@example.com` and the password `demonstracao`. The quotes and the links work without any other setup.

**To turn a text into a draft**, install [Claude Code](https://code.claude.com/docs) and sign in. To use the Anthropic API instead, which charges per use, set `LLM_PROVIDER=api` in `.env` and sign in:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Then press **Novo orçamento** and try the speech of the first image:

> Na sala é pintura de parede, 48 metros, e tem 3 portas para pintar também. Ele pediu ainda para trocar o rodapé, uns 20 metros.

**To record your voice**, download the speech model once (1.6 GB) and restart:

```bash
uv run python -m ditou.listening
```

## Privacy

- Recordings are turned into text on your machine and are not kept. The text goes to Claude with the names, units and descriptions of the catalog. Prices and customers do not.
- What was said is never saved or written to the log. Only the quote that the person reviewed is.
- The link of a quote has a random 256-bit code. The log records the type of page that was opened, never the address, because the address has that code.
- What belongs to another account answers the same as what does not exist. A test fails if a new function on quotes or on the catalog is not checked for this.

## Limits

- **It is not hosted anywhere**, and no real business has used it.
- Whoever has the link can approve. It records the answer and the time, and it is not a signature.
- Nothing is sent by itself: the business sends the link, by WhatsApp or as it prefers. There is no payment.
- There is one user per account, and no way to recover a password or confirm an email.
- Ten wrong passwords lock an email for 15 minutes. Someone who knows your email can use that to keep you out.
- Each account can make 50 drafts and 50 recordings a day, and all of them together 500 of each. These numbers are first guesses, and `.env` changes them.
- Recordings have up to 2 minutes, and browsers only allow them on `localhost` or HTTPS. I checked the recording screen in Chromium only.

## Code

Python 3.14, FastAPI, SQLAlchemy, PostgreSQL 18, Alembic, Jinja, Pydantic, the Anthropic SDK, faster-whisper, pytest and Testcontainers. The screens have no JavaScript framework, and the quote form works without JavaScript.

| Where | What it has |
|---|---|
| `ditou/core` | The rules, without database or web: statuses, rounding, and the check of what the model says |
| `ditou/quotes.py`, `catalog.py`, `accounts.py` | Everything that is saved |
| `ditou/listening.py`, `reading.py`, `drafting.py` | From sound to text, from text to services, and from services to lines to review |
| `ditou/llm.py` | The two ways to call Claude |
| `ditou/web` | Pages and forms |
| `evals` | The 40 speeches, the expected answers and the measurements |

To run the tests, with Docker running:

```bash
uv run pytest
```

They start their own PostgreSQL and do not touch the one above. No test calls a language model.

The design and the plans are in `docs/superpowers`, in Portuguese. The project was called Buddi, and its first version, in Next.js and Supabase, is in the history of `main`.

## License

[MIT](LICENSE). The Onest font has [its own license](ditou/web/assets/onest-LICENSE.txt), and the icons are from [Lucide](https://lucide.dev/license).
