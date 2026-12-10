# Async Avengers

**Team 5** ❤️ at the Claude Impact Lab, Munich, 10 December 2026.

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

`/` is the Vorab landing page; the check itself is at `/check` (`/check?example=lena` loads Lena).

"Prepare application" fills online forms in your own Google Chrome. Without Chrome, run `uv run playwright install chromium` once. It opens a visible window, fills only what the draft answers, and never sends the form.

### Landing page images

Drop these into `static/img/`; until a file is there, the page leaves its place out.

| File | Size (px) | Shows |
|---|---|---|
| `hero.webp` | 1672 × 941 | Pages of fine print, one line lit up |
| `story.webp` | 1672 × 941 | Lena at her desk late in the evening |
| `team.webp` | 1672 × 941 | Where Vorab was built: the Claude Impact Lab in Munich |

Before you push:

```bash
uv run ruff format .
uv run ruff check .
uv run pytest
```

## Stack

- **Backend:** Python 3.12 with FastAPI, Jinja2 templates and the Anthropic SDK (Claude Opus 5.5).
- **Frontend:** server-rendered HTML with a few pinned files, all served from `static/vendor/` so the app works offline. No npm, no build step.
  - [Basecoat](https://basecoatui.com) 1.4.5, Nova style (as on its homepage): shadcn-style components (cards, buttons, switches, badges, alerts) as plain CSS classes, plus its runtime (theme switcher) and the code-block, tabs, popover and date-picker scripts. The date picker runs on [Flatpickr](https://flatpickr.js.org) 4.6.13. Icons are [Lucide](https://lucide.dev) SVGs copied into the templates, as in Basecoat's docs.
  - [Quicksand](https://fonts.google.com/specimen/Quicksand) (variable, weights 300–700) from @fontsource-variable/quicksand 5.3.1, the one typeface for the landing page and the tool.
  - [Tailwind CSS](https://tailwindcss.com) 4.3.5 (browser build): utility classes for layout and spacing.
  - [HTMX](https://htmx.org) 2.0.11: live updates. A form or button asks the server for HTML and swaps it into the page.

See [CONTRIBUTING.md](CONTRIBUTING.md#ui) for how to build pages with them.

## How it works

Two steps. Reading a programme's rules is slow, so it happens once, ahead of time. Checking a company against the saved rules is fast, so it runs live on every change, which is what makes the on-stage twist possible.

```
1. Ahead of time, once per programme
   official rules (PDF or page) ──► pipeline/extract.py ──► data/rules/<programme>.json
                                    Claude, citations on      each rule: text, exact quote,
                                                              page, which question decides it

2. Live, on every change in the form
   six answers (form) ──► pipeline/knockout.py ──► verdict per programme ──► cards (HTMX)
                          reads only the saved     Apply / Fix first / Skip,
                          rules, never the PDF     with the deciding quote

3. Proof for the jury
   pipeline/baseline.py (plain chatbot) + pipeline/score.py ──► scorecard vs the answer keys
```

- **The form** asks the six questions in [INTENT.md](INTENT.md#the-six-questions). Their answers are the only input of the live check.
- **The shared shapes** (programme, rule, answers, verdict) live in `pipeline/models.py`.
- **Claude** is Opus 5.5 through the Anthropic SDK:
  - Reading rules uses **citations**, so every rule comes back with its exact quote and page.
  - Citations and structured output cannot be used in the same request, so getting typed JSON back is a **separate call**. Pass it the quotes as plain text, never the cited blocks.
  - Check `stop_reason` before reading the answer, and handle a refusal.
- **Saved runs** go to `results/`, so the demo works without the network.
- **`demo.py`** is the UI prototype at `/demo`. Its verdicts are hard-coded example data. The pipeline replaces it; don't build on its data.

## Project layout

```
app.py          FastAPI routes
demo.py         UI prototype at /demo, example data only (to be replaced by the pipeline)
templates/      HTML pages and the fragments HTMX swaps in
static/vendor/  Basecoat, Tailwind and HTMX, pinned, with their licences
pipeline/       one file per step: extract, knockout, baseline, score
prompts/        prompts as their own files
data/           programme rules and quotes, made-up companies, answer keys
results/        saved runs, so the demo works offline
tests/          tests for routes and scoring
```

Folders appear as the code that needs them is added.

## License

[MIT](LICENSE)

---

Made with ❤️ by **Team 5**, Async Avengers, at the Claude Impact Lab in Munich.
