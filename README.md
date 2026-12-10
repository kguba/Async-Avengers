# Async Avengers

Team 5 at the Claude Impact Lab, Munich, 10 December 2026.

Working on this repo? Read [CONTRIBUTING.md](CONTRIBUTING.md) first: branches, pull requests and who owns which area.

## Challenge: The tender test

Try AI on one finished tender and measure what it caught.

_Our approach and demo will be added here during the day._

## Run it

You need [uv](https://docs.astral.sh/uv/) and a Claude API key.

```bash
uv sync                      # installs Python 3.12 and all dependencies
cp .env.example .env         # then put your key in .env
uv run streamlit run app.py  # opens the app in your browser
```

Before you push:

```bash
uv run ruff format .
uv run ruff check .
uv run pytest                # once tests/ exists
```

## Project layout

```
app.py          Streamlit app (the page you demo)
pipeline/       one file per step: extract, knockout, baseline, score
prompts/        prompts as their own files
data/           public calls, made-up companies, answer keys
results/        saved runs, so the demo works offline
tests/          tests for the scoring
```

Folders appear as the code that needs them is added.

## License

[MIT](LICENSE)
