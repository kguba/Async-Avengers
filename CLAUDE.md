# CLAUDE.md

Read [INTENT.md](INTENT.md) for what we build and why. Follow [CONTRIBUTING.md](CONTRIBUTING.md) for every change in this repo. The rules that matter most:

- Make the smallest change that does the job. No speculative abstractions, no unused code.
- Comments are short and explain how or why, never what the line does. No ticket numbers, names or dates in code.
- Keep prompts in `prompts/` as their own files.
- UI: Basecoat components and colour tokens, Tailwind for layout, HTMX for live updates, as in the UI section of CONTRIBUTING.md. No npm and no custom JavaScript unless HTMX cannot do it.
- Write code, comments and commits in English. Add dependencies only when needed, and only under MIT, Apache-2.0 or BSD licences (ISC too; fonts may be SIL OFL).
- This repo is public. Never write secrets, non-public tender documents, personal data or private conversations into any file, commit, test fixture or log. Secrets go in `.env` only: each person's own keys, never shared, as in the API keys section of CONTRIBUTING.md. Never ask for a key's value or print it.
- Before saying a change works, run it and say what you ran.
- Never push to `main`. Work on a branch and open a pull request; a teammate approves it before merge.
- Rebase on `origin/main` before opening a pull request. Stay inside the branch's area; changes to `pipeline/models.py` or dependencies go in their own pull request.
- Do not commit or push unless asked. Commit subjects: `<type>: <what changed>`, under 60 characters.
