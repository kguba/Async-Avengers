# Async Avengers

Team 5 at the Claude Impact Lab, Munich, 10 December 2026.

Working on this repo? Read [CONTRIBUTING.md](CONTRIBUTING.md) first: branches, pull requests and who owns which area.

## Challenge: The tender test

Try AI on one finished tender and measure what it caught.

_Our approach and demo will be added here during the day._

## Run it

You need [uv](https://docs.astral.sh/uv/) and a Claude API key.

```bash
uv sync                          # installs Python 3.12 and all dependencies
cp .env.example .env             # then put your key in .env
uv run uvicorn app:app --reload  # open http://127.0.0.1:8000
```

Before you push:

```bash
uv run ruff format .
uv run ruff check .
uv run pytest
```

## Stack

- **Backend:** Python 3.12 with FastAPI, Jinja2 templates and the Anthropic SDK (Claude Opus 5.5).
- **Frontend:** HTML with Tailwind CSS for styling and HTMX for live updates, both loaded from a CDN. No npm, no build step.

## Project layout

```
app.py          FastAPI routes
templates/      HTML pages and the fragments HTMX swaps in
pipeline/       one file per step: extract, knockout, baseline, score
prompts/        prompts as their own files
data/           public calls, made-up companies, answer keys
results/        saved runs, so the demo works offline
tests/          tests for routes and scoring
```

Folders appear as the code that needs them is added.

## License

[MIT](LICENSE)
