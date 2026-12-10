# Intent

What we are building, for whom, and how we will know it works. If a change does not serve this, it does not belong in the repo today.

**In one sentence:** before a small company applies for public funding, our agent says Apply, Fix first or Skip, quoting the rule behind every verdict, and we measure how often it is right compared with a plain chatbot.

## The problem

A funding application can be rejected on a single rule the applicant never noticed: the project already started, earlier funding is over the cap, the own share is not covered. Finding grants and writing applications are already served by databases and AI tools, and some of them also check eligibility. What is missing is a pre-check you can trust: every verdict backed by the exact rule, and a measured rate of what it misses or invents.

## Who it helps

Small companies, start-ups and social enterprises in Germany looking for public funding programmes, and the advisers who help them.

## What we build

An agent that reads a funding call's rules, lists every requirement with the exact sentence it comes from, checks a company against each one and gives one verdict:

- **Apply:** every rule is met and the application is worth the time.
- **Fix first:** names the gap, the fix and what it unlocks. A missing fact is asked for, never guessed, and the check runs again.
- **Skip:** quotes the rule that rejects the company, or shows that applying costs more than it brings.

**Worth the time** is plain arithmetic: the grant amount comes from the call's rules; the hours, the hourly rate and the chance of approval are entered by the person. The tool calculates and shows the range. The AI never estimates approval chances: nobody has the data.

## How we prove it: the tender test

Our challenge is to try AI on one **finished tender** and measure what it caught. We read "tender" as a public funding call, and "finished" as a call that has closed, so its rules are final and public.

Both runs use the **same model and the same call document**. Our agent runs its full pipeline with quotes. The plain chatbot gets the document and one prompt, nothing else. Each side runs **three times**, and we show the range, not the best run.

### 1. Requirements: found, missed, invented

| Run | Found | Missed | Invented |
|---|---|---|---|
| Our agent | | | |
| Plain chatbot, one prompt | | | |

- **Answer key:** the call's real requirements, **one checkable condition per line**, written by one person and checked by a second **before the first AI run**. It is not changed afterwards.
- **Found / Missed:** requirements from the answer key the run did or did not list.
- **Invented:** requirements the run listed that are not in the call's rules. A person checks every listed requirement that matches nothing in the answer key. If the rule really is in the call, it is reported separately as "found, missing from the key" and the key stays as it was. For our agent, a quote that does not appear in the document counts as invented.

### 2. Verdicts: right or wrong

Three made-up companies, built so the right answer is known in advance: one should get **Apply**, one **Fix first**, one **Skip**. For each, the expected verdict and the rule that decides it are written down before any run.

| Run | Right verdict | Right rule quoted |
|---|---|---|
| Our agent | of 3 | of 3 |
| Plain chatbot, one prompt | of 3 | of 3 |

We report the numbers as they come out, including where the plain chatbot wins.

## Scope for today

| Step | Today |
|---|---|
| Company context (made-up companies) | Build |
| Read the rules, quote each requirement | Build first: both measurements depend on it |
| Knockout check with Apply / Fix first / Skip, and check again | Build |
| Worth the time: arithmetic on the person's own numbers | Build |
| Both scorecards against their answer keys, plus the plain-chatbot baseline | Build |
| Combine grants: which can run together, which block each other | Next steps: needs the rules of several programmes and the rules on combining them, which are usually not in the call |
| Search and rank programmes from the Förderdatenbank | Faked with a few hand-picked programmes |
| Draft the application, review and submit | Next steps, shown in the demo only |

## Goals

- Every verdict and every finding the agent shows has a quote and its place (page or section) in the call's rules.
- Both scorecards run end to end on one finished call by 16:45, with a saved run as a fallback for the demo.

## Not doing

- Submitting anything on someone's behalf. A person always reviews and submits.
- Estimating approval chances with AI.
- Using real company documents or any non-public document. The repo is public.
- Giving funding or legal advice. The agent shows what the rules say; the decision stays with the applicant.

## It fails, even if it runs, when

- It states a requirement or a verdict it cannot quote.
- It fills in a missing fact instead of asking for it.
- An answer key is adjusted after seeing the results.
- The plain chatbot is given less than our agent, so the comparison proves nothing.

## Open decisions

- **The reading of "tender":** we read it as a funding call. Check with a mentor that the organisers did not mean a procurement tender.
- **The finished call** we test on: one from the organisers or a mentor. It should fit the users we pitch to.
- **The tech stack:** Python with Streamlit, or TypeScript with Next.js, depending on what the team can build in today.
