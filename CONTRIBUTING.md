# Contributing

How we write code in this repo. Short on purpose: read it once, then build.

## The bar

- **Main always works.** Anyone should be able to clone `main` and run the demo. If you break it, fixing it comes first.
- **Simple beats clever.** The smallest change that does the job. No abstractions for things that happen once, no code for "later".
- **Delete what you don't use.** No commented-out code, no dead files, no unused dependencies.
- **Names explain the code.** A good name saves a comment. `score_missed_issues()`, not `process()`.
- **English everywhere.** Code, comments, commits and docs. Input documents can be in any language.
- **Few, permissive dependencies.** Add a library only when it saves real work, and only under a permissive licence (MIT, Apache-2.0, BSD).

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

## Branches, commits and pull requests

- Branch from `main`: `feature/<short-name>` or `fix/<short-name>`.
- Commit subject: `<type>: <what changed>`, lowercase, under 60 characters. Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`.
  Example: `feat: compare findings against known issues`
- One change per commit. Small pull requests, merged the same hour they are opened.
- **No direct pushes to `main`.** Every change goes through a pull request and needs one approval from a teammate who ran it, not just read it. Never approve your own pull request.
- Never force-push to `main`.

## Before you push

- [ ] It runs from a clean checkout.
- [ ] Tests and lint pass.
- [ ] No secrets, private data or debug leftovers in the diff. Read your own diff.

## This repo is public

Everything here can be read, copied and reused by anyone, forever, including after a file is deleted (git keeps history).

**Never commit:**

- **Secrets:** API keys, tokens, passwords. Keep them in `.env` (already in `.gitignore`) and add the variable name, with no value, to `.env.example`.
- **Non-public tender documents:** bids, prices, bidder names, evaluation sheets or anything marked confidential. Use only publicly published tenders, or data we anonymised or made up ourselves. Keep anything non-public in `private/`, which git ignores.
- **Personal data:** names, emails, phone numbers or signatures from documents, and contact details of team members or partners.
- **Company or employer material:** code, documents or data you do not have the right to share under the MIT licence.
- **Code written before the event:** everything here is built on the day, by this team.
- **Private conversations:** chats, emails or meeting notes. Summarise the decision in plain words instead.
- **Model output built from private data:** logs, eval results and cached responses count as data too.

If something private is pushed by mistake, tell the team at once. Deleting the file is not enough: the secret must be revoked and the history cleaned.

## Working with Claude Code

We build this with Claude Code. `CLAUDE.md` tells it to follow this file. You own every line it writes: read the diff and run it before you push.
