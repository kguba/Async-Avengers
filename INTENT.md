# Intent

What we are building, for whom, and how we will know it works. If a change does not serve this, it does not belong in the repo today.

**In one sentence:** before a small company applies for public funding, our agent shows which rule of the call would reject it, quoting the rule, and we measure how much it catches compared with a plain chatbot.

## The problem

A funding application can be rejected on a single rule the applicant never noticed: the project already started, earlier funding is over the cap, the own share is not covered. Existing tools mostly match programmes and help write applications. We want to show, before anyone starts writing, which rule would reject the application, with the rule quoted as proof.

## Who it helps

Small companies and social enterprises in Germany looking for public funding programmes, and the advisers who help them.

## What we build

An agent that reads a funding call's rules, lists every requirement with the exact sentence it comes from, and checks a company against each one:

- **Met:** the company qualifies on this point.
- **Not met:** the agent says no and quotes the rule that rejects the company.
- **Information missing:** the company adds the fact and the check runs again. The agent never guesses.

## How we prove it: the tender test

Our challenge is to try AI on one **finished tender** and measure what it caught. We read "tender" as a public funding call, and "finished" as a call that has closed, so its rules are final and public. We run the same call twice and compare both runs with an answer key:

| Run | Found | Missed | Invented |
|---|---|---|---|
| Our agent | | | |
| Plain chatbot, one prompt | | | |

- **Answer key:** the call's real requirements, listed by hand **before the first AI run** and not changed afterwards.
- **Found / Missed:** requirements from the answer key the run did or did not list.
- **Invented:** requirements the run listed that are not in the call's rules. A person checks every listed requirement that matches nothing in the answer key. If the rule really is in the call, it is reported separately as "found, missing from the key" and the key stays as it was. For our agent, a quote that does not appear in the document counts as invented.

We report the numbers as they come out, including if the plain chatbot wins on a column.

## Scope for today

| Step | Today |
|---|---|
| Company context (made-up company) | Build |
| Read the rules, quote each requirement | Build first: the proof depends on it |
| Knockout check: met / not met / missing, check again | Build |
| Scorecard against the answer key, plus the plain-chatbot baseline | Build |
| Search and rank programmes from the Förderdatenbank | Faked with a few hand-picked programmes |
| Draft the application, review and submit | Next steps, shown in the demo only |

## Goals

- Every finding the agent shows has a quote and its place (page or section) in the call's rules.
- The scorecard runs end to end on one finished call by 16:45, with a saved run as a fallback for the demo.

## Not doing

- Submitting anything on someone's behalf. A person always reviews and submits.
- Using real company documents or any non-public document. The repo is public.
- Giving funding or legal advice. The agent shows what the rules say; the decision stays with the applicant.

## It fails, even if it runs, when

- It states a requirement it cannot quote.
- It fills in a missing fact instead of asking for it.
- The answer key is adjusted after seeing the results.

## Open decisions

- **The finished call** we test on: one from the organisers or a mentor.
- **The tech stack:** Python with Streamlit, or TypeScript with Next.js, depending on what the team can build in today.
