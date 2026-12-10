# Contributing

How we write code in this repo. Short on purpose: read it once, then build.

## The bar

- **Main always works.** Anyone should be able to clone `main` and run the demo. If you break it, fixing it comes first.
- **Simple beats clever.** The smallest change that does the job. No abstractions for things that happen once, no code for "later".
- **Delete what you don't use.** No commented-out code, no dead files, no unused dependencies.
- **Names explain the code.** A good name saves a comment. `score_missed_issues()`, not `process()`.
- **English everywhere.** Code, comments, commits and docs. Input documents can be in any language.
- **Few, permissive dependencies.** Add a library only when it saves real work, and only under a permissive licence (MIT, Apache-2.0, BSD, ISC; for fonts, the SIL Open Font License).

## Comments

Comments explain **how something works or why it is done this way**, never what the next line obviously does.

- One or two lines. If a comment needs a paragraph, the code needs to be simpler.
- Put them where a reader would get stuck: a non-obvious rule, a workaround, a prompt design choice.
- No ticket numbers, names, dates or chat history in comments. That belongs in the commit message.

```python
# Good: explains why
# Retry once on timeout: the API sometimes drops long requests on the first try.

# Bad: repeats the code
# call the API
```

## Prompts

Prompts are code. Keep them in their own files under `prompts/`, not buried in strings, so the team can read and review them. A prompt change goes through the same review as any other change.

## UI

Pages are HTML rendered by FastAPI with Jinja2. Every page extends `templates/base.html`, which loads the pinned UI files from `static/vendor/`: Basecoat's Nova style and scripts, Tailwind and HTMX.

- **Components come from [Basecoat](https://basecoatui.com/introduction/)**, with its own class names and variants:

  | Need | Markup |
  |---|---|
  | Card | `<div class="card"><header><h2>…</h2><p>…</p></header><section>…</section></div>` |
  | Button | `<button class="btn">`, variants `data-variant="outline"`, `"secondary"`, `"ghost"`, `"destructive"`, sizes `data-size="sm"` |
  | Badge | `<span class="badge">`, same variants |
  | Switch | `<input type="checkbox" role="switch" class="input">` |
  | Select | `<select class="select">` |
  | Alert | `<div class="alert"><h2>…</h2><section>…</section></div>`, `data-variant="destructive"` for errors |

- **Use Basecoat's own elements and its icons first.** Check the [Basecoat docs](https://basecoatui.com/introduction/) for each piece; build a component or icon yourself only when Basecoat has nothing for that need. Icons are inline [Lucide](https://lucide.dev) SVGs, as in Basecoat's examples. A component that needs Basecoat's JavaScript gets that one pinned file in `static/vendor/`, with its licence in `LICENSES.md`.
- **Shapes.** Every button is a pill and a coloured band is a rounded panel inset from the page edges: both set once in `templates/base.html` (`.btn` and `.band`). Use `class="band"` for a full-width section with a background instead of a border line, and don't add per-button rounding.
- **Which Basecoat component for which part of the screen.** Read its markup in the docs (`https://basecoatui.com/components/<name>/`) before writing it. Anything not on this list: ask in the team channel before building it. Colour has two jobs only: the terracotta accent for primary buttons and step numbers, and one colour per verdict (green Apply, teal Expect less, amber Fix, blue Ask, red Skip). Set a verdict's colour with `data-tone="<verdict>"`; the tokens live in `templates/base.html` and switch for dark mode. Everything else stays monochrome.

  | Part of the screen | Basecoat component |
  |---|---|
  | Page header with the founder and "Example data" | [item](https://basecoatui.com/components/item/), [avatar](https://basecoatui.com/components/avatar/), [badge](https://basecoatui.com/components/badge/) |
  | Answers panel | [accordion](https://basecoatui.com/components/accordion/) with [field](https://basecoatui.com/components/field/), [label](https://basecoatui.com/components/label/), [input](https://basecoatui.com/components/input/), [input-group](https://basecoatui.com/components/input-group/) (€ and %), [native-select](https://basecoatui.com/components/native-select/), [switch](https://basecoatui.com/components/switch/), [checkbox](https://basecoatui.com/components/checkbox/), [textarea](https://basecoatui.com/components/textarea/), [button](https://basecoatui.com/components/button/) |
  | Results summary | one row per verdict: its [badge](https://basecoatui.com/components/badge/), then the programmes as links to their cards |
  | Verdict card | [card](https://basecoatui.com/components/card/), [badge](https://basecoatui.com/components/badge/), [item](https://basecoatui.com/components/item/), muted tiles for amount and deadline, [separator](https://basecoatui.com/components/separator/) |
  | Fixes to do | [checkbox](https://basecoatui.com/components/checkbox/) per fix, [progress](https://basecoatui.com/components/progress/) |
  | Question to copy | [code-block](https://basecoatui.com/components/code-block/), or [input-group](https://basecoatui.com/components/input-group/) with a copy button and [tooltip](https://basecoatui.com/components/tooltip/) |
  | Dates | [date-picker](https://basecoatui.com/components/date-picker/) (needs Flatpickr, vendored) |
  | "Skipped" group | [collapsible](https://basecoatui.com/components/collapsible/), [marker](https://basecoatui.com/components/marker/) |
  | Rule quote and source | [hover-card](https://basecoatui.com/components/hover-card/) or [popover](https://basecoatui.com/components/popover/); a plain link otherwise |
  | Phone layout | [tabs](https://basecoatui.com/components/tabs/) (Results, Answers) |
  | Loading | [spinner](https://basecoatui.com/components/spinner/), or [skeleton](https://basecoatui.com/components/skeleton/) on first load |
  | Empty or error | [empty](https://basecoatui.com/components/empty/), [alert](https://basecoatui.com/components/alert/) |
  | Dark mode | [theme-switcher](https://basecoatui.com/components/theme-switcher/) |
  | A verdict that changed | [toast](https://basecoatui.com/components/toast/), only if it reads well |
  | Scorecard | [table](https://basecoatui.com/components/table/) or [chart](https://basecoatui.com/components/chart/) |
  | "Checking rules" moment | [trace](https://basecoatui.com/components/trace/) |
- **Tailwind is for layout only:** grid, flex, spacing, widths. For colours, use Basecoat's tokens (`bg-background`, `bg-muted`, `text-muted-foreground`, `border-border`, `bg-primary`) so dark mode keeps working. Avoid fixed colours like `bg-white`.
- **Live updates go through HTMX:** the server returns an HTML fragment, and HTMX swaps it in. Fragments are templates whose names start with `_`, such as `_connection.html`. No custom JavaScript unless HTMX cannot do it.
- **Dark mode** is a `dark` class on `<html>`; Basecoat restyles everything from it, and its theme switcher sets and remembers it.
- **Updating a UI file:** download the new pinned version into `static/vendor/`, update its version in `README.md` and its licence in `static/vendor/LICENSES.md`, and do it in its own pull request.

## Branches, commits and pull requests

`main` is the final version: it is what we demo and submit. All work happens on short-lived branches.

- Branch from the latest `main`: `feature/<short-name>` or `fix/<short-name>`. One piece of work per branch, merged within about an hour, then deleted.
- Commit subject: `<type>: <what changed>`, lowercase, under 60 characters. Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`.
  Example: `feat: compare findings against known issues`
- One change per commit. Small pull requests, merged the same hour they are opened.
- **No direct pushes to `main`.** Every change goes through a pull request and needs one approval from a teammate who ran it, not just read it. Never approve your own pull request.
- Merge with **Squash and merge**. The pull request title becomes the commit on `main`, so write it as a short, clear subject.
- Never force-push to `main`. After a rebase you may force-push your own branch, with `git push --force-with-lease`.

### Staying in sync

Whenever something is merged into `main`, update your branch:

```bash
git fetch origin
git rebase origin/main
```

## Working in parallel

- **Shared shapes first.** The data types every step uses (requirement, verdict, company profile) live in `pipeline/models.py`. They change only in their own small pull request, announced to the team.
- **One owner per area.** Agree the owners at the start of the day in the team channel, and stay inside your area:

  | Area | Files |
  |---|---|
  | Requirement extraction | `pipeline/extract.py`, `prompts/extract.md` |
  | Knockout check and verdicts | `pipeline/knockout.py`, `prompts/knockout.md` |
  | Baseline and scoring | `pipeline/baseline.py`, `pipeline/score.py`, `tests/` |
  | UI | routes in `app.py`, `templates/` |
  | Data and answer keys | `data/` |

- **Shared files.** Routes in `app.py` belong to the UI owner; the other areas expose plain functions for it to call. Dependency changes go in their own pull request. If `uv.lock` conflicts, fix `pyproject.toml` and run `uv lock` to regenerate it; never edit `uv.lock` by hand.

## Adding rules without code

Collecting the rules is research, not coding. Anyone can do it, and the demo depends on it.

1. Copy [`data/programmes/TEMPLATE.md`](data/programmes/TEMPLATE.md) into a doc, or straight into the team channel.
2. Fill it in for one programme: the official source, then each rule **copied word for word** with its page or section, the question (1–6) it depends on, and what it means for Lena.
3. Write Lena's expected verdict, with and without the GbR twist, **before anyone runs the AI**. These are the answer key.
4. Post it in the team channel. A developer saves it as `data/programmes/<programme>.md` through a pull request, and a second person checks the quotes against the source.

Only public sources. If a rule can't be quoted from an official page or document, it doesn't go in the demo.

## End of the day

| Time | What happens |
|---|---|
| 15:45 | Feature freeze. Only fixes after this. |
| 16:15 | A full run is saved to `results/` and merged, so the demo works offline. |
| 16:30 | Final `main`. Everyone checks the demo on the demo laptop, and `main` is tagged `demo`. |
| 16:45 | The repo link is submitted. |

## Before you push

- [ ] It runs from a clean checkout.
- [ ] Tests and lint pass.
- [ ] No secrets, private data or debug leftovers in the diff. Read your own diff.

## API keys

Everyone uses their **own account and their own keys**, stored **only on their own laptop**.

| Key | Variable in `.env` | Where to get it |
|---|---|---|
| Anthropic (Claude) | `ANTHROPIC_API_KEY` | The key handed out for the event |
| Apify | `APIFY_TOKEN` | Your own Apify account: Settings → API & Integrations |

1. Copy `.env.example` to `.env` and fill in your own values. `.env` is in `.gitignore`, so git never picks it up.
2. Use exactly these variable names. The code reads them from the environment, so the same code works on every laptop.
3. Set a spending limit on your Apify account. Each person pays for their own runs.
4. Never share a key. Don't send it to teammates or paste it into code, commits, pull requests, Slack or a chat with an AI.
5. The demo doesn't call Apify live. It reads the saved results in `data/`, so the demo laptop only needs the Anthropic key.
6. If a key ends up anywhere public, delete it in that service's console straight away and create a new one. After the hackathon, everyone deletes their own keys.

## This repo is public

Everything here can be read, copied and reused by anyone, forever, including after a file is deleted (git keeps history).

**Never commit:**

- **Secrets:** API keys, tokens, passwords. Keep them in `.env` (already in `.gitignore`) and add the variable name, with no value, to `.env.example`. See [API keys](#api-keys).
- **Non-public tender documents:** bids, prices, bidder names, evaluation sheets or anything marked confidential. Use only publicly published tenders, or data we anonymised or made up ourselves. Keep anything non-public in `private/`, which git ignores.
- **Personal data:** names, emails, phone numbers or signatures from documents, and contact details of team members or partners.
- **Company or employer material:** code, documents or data you do not have the right to share under the MIT licence.
- **Code written before the event:** everything here is built on the day, by this team.
- **Private conversations:** chats, emails or meeting notes. Summarise the decision in plain words instead.
- **Model output built from private data:** logs, eval results and cached responses count as data too.

If something private is pushed by mistake, tell the team at once. Deleting the file is not enough: the secret must be revoked and the history cleaned.

## Working with Claude Code

We build this with Claude Code. `CLAUDE.md` tells it to follow this file. You own every line it writes: read the diff and run it before you push.
