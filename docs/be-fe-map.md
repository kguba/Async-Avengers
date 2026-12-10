# From the stand-in to the real engine: backend → frontend map

First written on 10 Dec 2026, 14:10, from `origin/main` at `a85b0c9`. Updated from `042e62b`,
after #29 merged: the six research files are now on `main`, and the scorecard runs on the
knockout engine. **The knockout scorecard gets 8 of 16 verdicts right and 3 of Lena's 6
(section 4), so the stage stays on the stand-in for now.**

**Short version.** The verdict names already match: knockout, the stand-in and the screens all
use `apply`, `apply_less`, `fix_first`, `ask_first`, `skip`. Only the shared `Verdict` model says
`apply_reduced`, and nothing on the screens reads it. So a small adapter can turn a knockout
`Result` into the card object the templates already read. The real gaps are in what the cards
show: the deciding quote (the cards don't show one today), deadlines, euro amounts, the programme
page link, the "better option" on Skip cards, and the KfW "fixes done" ticks. For the stage, the
screens should read saved knockout runs, so the live demo makes no Claude calls, and fall back to
the stand-in for any answers that have no saved run.

## 1. What the backend produces

### Research: `results/research/<programme>.json`, one per programme

Shape: `Research`, `pipeline/research.py:100-114`. Written by `research.py:342-343` (CLI) and by
the agents button, `agents.py:103-104`.

| Field | What it holds |
|---|---|
| `programme_id` | Slug taken from the source URL, `research.py:187`. The six demo files use the same ids as the stand-in. |
| `name` | Official long name, e.g. "ERP-Gründerkredit – StartGeld (KfW 067)" |
| `kind` | `grant`, `loan`, `guarantee`, `equity`, `other` (str) |
| `amount` | Free text as the source states it, e.g. "50% of eligible costs, up to €36,000 over twelve months". Sage's is in USD. |
| `open_until` | `date` or `None`, read by the model |
| `source_url` | The Förderdatenbank link the programme came from. For KfW and Start?Zuschuss! it is a PDF, not a programme page. |
| `rules` | `list[Rule]` (`models.py:19-34`): `id`, `requirement`, `quote`, `place`, `question`. Rules from research leave `level`, `fails_if`, `reach`, `action` and `source` empty. |
| `facts` | `list[Fact]` (`research.py:75-79`): `topic` ∈ amount, deadline, effort, combining, other; `fact`, `quote`, `place` |
| `experiences` | `list[Experience]` (`research.py:82-86`), unofficial. All six saved files have 0, because the forum quotes were removed for the public repo. |
| `not_stated`, `unverified`, `fetched`, `why_picked` | Notes from the research run, not needed on the cards |

What the six saved files contain:

| Programme | Rules | `open_until` | What the deadline facts say |
|---|---|---|---|
| kfw-startgeld | 24 | None | The one "deadline" fact is the commitment fee (0.15% a month), so it is tagged with the wrong topic |
| munich-impact-incubator | 18 | **None** | "The application period for the October 2026 to February 2027 round has expired" |
| nachhaltig-wirken | 12 | 2026-04-16 | Third round ended 16 April 2026, no fourth round |
| sage-impact | 9 | 2027-01-15 | none |
| start-zuschuss | 11 | None | "Special application deadlines apply"; the guideline ends on 30 June 2027 |
| women-techeu | 14 | 2027-06-15 | Full proposals due 14/01/2027, 01/04/2027, 08/07/2027; weekly eligibility checks |

### Knockout: `knockout.Result`, one per programme

`pipeline/knockout.py:74-85`. Made by `check_programme` (`:106-125`), which reads research first and
the hand-made rules in `data/rules/` otherwise (`load_programme`, `:97-103`).

| Field | Meaning |
|---|---|
| `programme_id` | Same id as the research file and the stand-in |
| `verdict` | One of `VERDICTS` (`:43`): `apply`, `apply_less`, `fix_first`, `ask_first`, `skip`. Fixed code picks it, worst first (`DECIDING`, `:46-52`; `verdict()`, `:199-210`). |
| `deciding` | `list[Finding]`: the rules that set the verdict. Each has `rule` (with `quote` and `place`), `status`, `reason` (one sentence, from Claude) and `action`. Empty for `apply` and for a closed deadline. |
| `fixes` | `action` text of every `fixable` finding (`:205`) |
| `questions` | `action` text of every `missing` and `unclear` finding, in one list (`:206-208`). In the prompt, `missing` is a question for the company and `unclear` a question for the funder (`prompts/knockout.md`). |
| `to_check` | `check_yourself` actions; they never change the verdict (`:209`) |
| `findings` | Every rule with its status, not only the deciding ones |
| `amount` | `research.amount` copied over as text (`:123`) |
| `closed` | The quoted deadline `Fact` when `open_until` has passed. Then the verdict is `skip` with no Claude call and no deciding rule (`:117-118`, `:128-132`). |
| `experiences` | Copied from research, never sent to Claude (`:124`) |

A refusal, a cut-off answer, or a programme with no saved rules raises `CheckStopped`
(`:88-89`, `:115-116`, `:178-181`).

### Decide and combine

- `decide.Outcome` (`pipeline/decide.py:55-65`): `outcome` ∈ `apply`, `fix`, `not_worth`, `ask`; plus
  `worth` (€ low/high range, `:38-44`), `rejected_by` quotes, `gaps` (requirement, quote, place, fix),
  `unlocks`, `questions`, `prepare_application`. Logic in `decide()` (`:89-122`). `worth` needs
  hours, hourly rate and a chance range entered by the person, plus a euro amount: for grants it is
  read from the amount text by `euros()` (`:77-86`), which returns None for Sage's USD amounts; loans
  need `--amount`.
- `combine.Link` (`pipeline/combine.py:33-39`): `first`, `second`, `relation` ∈ together, blocks,
  opens, unclear; `reason`; `quotes`. Made only from `combining` facts (`:43-50`). KfW, Munich,
  Start?Zuschuss! and Women TechEU have such facts.
- Today these show only in the "Run the real agents" panel (`templates/_agent_job.html:54-78`), not
  on the cards.

### How "Run the real agents" works today

`templates/_agents.html` has four buttons. Each posts the answers form to `/agents/<step>`
(`agents.py:60-152`). A thread runs the step and the panel polls `/agents/jobs/<id>` every 2 s
(`_agent_job.html:8`). Step 3 runs `decide.check_all` on every saved programme
(`agents.py:111-125`) and keeps the results in memory, keyed by the answers JSON
(`CHECKED`, `agents.py:51`, `:122`), so step 4 doesn't pay for them again. The results are
drawn in the panel (`_agent_job.html:38-52`), not on the verdict cards. A restart forgets them.

## 2. What our screens read from the stand-in today

`check()` is called in three places: the landing page example (`app.py:47`), the landing
preview with GbR and signed-order switches (`app.py:60`), and every results screen
(`app.py:307`, with the ticked `done` boxes from `app.py:304`). The scorecard no longer calls
it: since #29 it runs knockout (`pipeline/score.py:54-64`).

The card object is `fake_checker.Result` (`pipeline/fake_checker.py:55-70`):

| Field | Read by |
|---|---|
| `id` | card id, view transitions, verdict-change highlight (`_verdicts.html:15-17`, `:90`); Next steps link (`_next_steps.html:26`) |
| `verdict` | badge, order, summary bars and counts (`_verdicts.html:14`, `:87`, `:101`; `_summary.html`; `_words.html:5`; `_preview.html:6`) |
| `programme` | card title (`_verdicts.html:21`), skipped list (`:109`), Next steps title (`_next_steps.html:22`), preview (`_preview.html:10`) |
| `reason` | one line under the title (`_verdicts.html:22`; `_preview.html:11`) |
| `decides` | who still decides, after the reason (`_verdicts.html:22`) |
| `amount_eur` | "Amount" tile, an int (`_verdicts.html:25-28`) |
| `deadline`, `deadline_note` | "Deadline" tile (`_verdicts.html:31`); Next steps notes (`_next_steps.html:7-8`) |
| `fixes` (`Fix`: `id`, `text`, `done`) | "To do first" list and progress (`_verdicts.html:34-47`); Next steps checkboxes, whose values are the fix ids (`_next_steps.html:6`, `:20`) |
| `question` | "Ask them first" block with Copy (`_verdicts.html:50-61`); Next steps item (`_next_steps.html:7`) |
| `better` (`name`, `why`, `url`) | "Better option" link on Skip cards (`_verdicts.html:64-73`) |
| `programme_url` | "Programme page" button, "Calls page" link, Next steps "Open" (`_verdicts.html:56`, `:77-78`; `_next_steps.html:26`) |
| `source_url`, `source_label` | "Source: …" link (`_verdicts.html:81-82`) |

The verdict styles already use `apply_less` (`templates/_styles.html:2-8`).

## 3. The gap, field by field

| Card field | From the backend | Gap |
|---|---|---|
| `id` | `Result.programme_id` | none |
| `verdict` | `Result.verdict` | none: same five names. Only `models.Verdict` says `apply_reduced` (`models.py:82`); the scorecard converts the name (`score.py:64`). |
| `programme` | `Research.name` | The official names are long ("ERP-Gründerkredit – StartGeld (KfW 067)"). Keep a short-name table for the six, or accept the long names. |
| `reason` | `deciding[0].reason`; `closed.fact` when closed | No line for `apply`: use a fixed "You meet the rules we checked." With several deciding rules, join them or show the first. |
| *(new)* quote | `deciding[i].rule.quote` + `place`, `closed.quote` | **The cards show no quote today**, but "the official rule behind each" verdict is the product. Needs a small quote block in `_verdicts.html` (like the one in `_agent_job.html:6`). |
| `decides` | none | Not in the backend. Keep the stand-in's per-programme text (jury, bank, programme). |
| `amount_eur` | `Result.amount` (text) | The backend gives text, not an int. The stand-in works out Start?Zuschuss!'s "€10,000 now" from half the costs (`fake_checker.py:158-174`); knockout only says this in the `partly` finding's `reason`. Show the amount text, or keep the stand-in's number for this one card. |
| `deadline`, `deadline_note` | `Research.open_until`, `deadline` facts, `closed` | The research doesn't match the story: Munich has `open_until` None (so knockout won't skip it by date), Start?Zuschuss! has no "10 Jan 2027, 12:00", Women TechEU says 15 Jun 2027 where the story says "22 Dec 2026 eligibility check", and KfW's "Today, apply before you sign" comes from the order date (`fake_checker.py:192-198`), not from a date. Keep the stand-in's deadline text for the six. |
| `fixes` | `findings` with `status == "fixable"`: `Fix(id=rule.id, text=action)` | Fix ids become rule ids (e.g. `kfw-startgeld-7`) instead of `kfw-bank` / `kfw-liable`; that works as long as the saved run stays the same. |
| fixes `done` | none | **Knockout has no input for "this fix is done".** Proposal: mark the ticked `fixable` findings as `ok` and call `knockout.verdict()` again. It is plain code (`knockout.py:199-210`), so no Claude call. Then two ticks turn KfW from Fix first to Apply, as on stage now. |
| `question` | `findings` with `status == "unclear"` → `action` | `Result.questions` mixes questions for the funder (`unclear`) with questions for the company (`missing`), so read `findings` to tell them apart. The stand-in's Women TechEU question is a ready-to-send email paragraph; knockout's is one question. A `missing` question should send the person back to the form, not show a Copy box. |
| `better` | none | Not in the backend. Keep the stand-in's two "better option" links, or drop them for real runs. |
| `programme_url` | `Research.source_url` | Often a PDF (KfW, Start?Zuschuss!). Keep the stand-in's programme pages for the six. |
| `source_url`, `source_label` | `Research.source_url`; `deciding[0].rule.place` | Rules have a `place` (page or section) but no URL of their own; `fetched` lists every page read. Label: the deciding rule's `place`, or the research `name`. |
| *(not on cards)* | `to_check`, `experiences`, `Outcome.worth`, `combine.Link` | Not needed for the stage; they stay in the agents panel. |

Other mismatches:

- `models.Verdict` (`models.py:79-93`) is not used by knockout, and a closed-deadline `skip` has no
  deciding rule, so it would fail that model's check (`:88-93`).
- The landing page says "These are Lena's real results, from the same rules the check uses"
  (`templates/landing.html:189`). That is only true once the screens read knockout.
- `/demo` (`demo.py`) has its own `check()` and is not part of this change.

## 4. How to wire it, step by step

The stage stays offline: the screens read saved knockout runs from a file, and live Claude runs
happen only from the existing "Run the real agents" button.

### Step 0, done: the knockout scorecard

#29 merged `results/scorecard.json`, run at 13:09 UTC with `claude-opus-5-5` against the answer
key `data/answer_keys/verdicts.json` (6 cases, 16 verdicts). Knockout ran once; the plain chatbot
ran three times.

| Programme | Knockout | Plain chatbot (3 runs) |
|---|---|---|
| Sage Impact | 1 of 4 | 1-2 of 4 |
| Start?Zuschuss! | 1 of 3 | 1 of 3 |
| KfW StartGeld | 2 of 3 | 0-1 of 3 |
| Women TechEU | 0 of 2 | 0 of 2 |
| Munich Impact Incubator | 2 of 2 | 0 of 2 |
| Nachhaltig wirken | 2 of 2 | 0-1 of 2 |
| **All** | **8 of 16** | **3-4 of 16** |

Where knockout differs from the answer key:

| Case | Programme | Answer key | Knockout |
|---|---|---|---|
| lena | Sage Impact | apply | ask_first |
| lena | Start?Zuschuss! | apply_reduced | ask_first |
| lena | Women TechEU | ask_first | skip |
| lena-gbr-2024 | Sage Impact | apply | ask_first |
| lena-gbr-2024 | Women TechEU | ask_first | skip |
| lena-kfw-fixed | KfW StartGeld | apply | fix_first |
| berlin | Start?Zuschuss! | fix_first | ask_first |
| nobody-full-time | Sage Impact | fix_first | ask_first |

What this means for the plan:

- **The gate fails.** For Lena, knockout gets KfW (fix first), Munich and Nachhaltig wirken
  (skip) right. It turns Sage and Start?Zuschuss! into Ask first and Women TechEU into Skip. On
  stage that would replace the story's Apply, Expect less and Ask first with two Ask firsts and a
  Skip. Steps 1-5 wait, and the stage stays on the stand-in. `/scorecard` shows the real engine,
  beating the plain chatbot by 8 to 3-4.
- **Munich came out right** (skip in both cases), even though its research has no `open_until`
  (question 3 below). With no passed date, that Skip comes from a `stops` finding on one of
  its rules.
- **`lena-kfw-fixed` misses because of the missing input**, not because the rules were read
  wrong. The answers have no field for a done fix, so knockout checks that case as if nothing
  were done (`pipeline/score.py:68`). The ticked-fix recompute in step 2 (question 2) would cover
  it.
- **Five of the eight misses are Ask first where the key expects Apply, Expect less or Fix first.** In
  `DECIDING` (`knockout.py:46-52`), any `missing` or `unclear` rule outranks `fixable` and
  `partly`, and a rule Claude leaves out also counts as `unclear` (`knockout.py:187-194`).
- **Women TechEU's Skip means a `stops` finding** (Women TechEU has no passed deadline). The
  answer key expects Ask first because "deep tech" is open to reading.
- **The scorecard saves only verdicts, not reasons**, so the three Lena misses were run again
  live (below).

### Why knockout misses Lena's story: a live run

Run on 10 Dec 2026 with Lena's answers (`data/companies/lena.json`) and the saved research:
`uv run python -m pipeline.knockout data/companies/lena.json sage-impact start-zuschuss women-techeu`.
All three Claude calls returned a verdict, each resting on a saved quote. Knockout gave the same
verdicts as in the scorecard.

| Programme | Knockout | Story | Deciding rule (paraphrased; place as saved) | Questions knockout raises |
|---|---|---|---|---|
| Sage Impact | Ask first | Apply | Two `missing` rules: less than USD 1.5M equity raised; at least one full-time founder based in France, Germany, Portugal, Spain or the UK (Eligibility section, programme page) | How much equity has been raised? Where is each full-time founder based? Does carer software fit an eligible impact area? |
| Start?Zuschuss! | Ask first | Apply, but expect less | One `unclear` rule: the founding may be at most two years before the application (Section 3.3, Richtlinie 7071-W). Lena registered on 1 Mar 2025, so she fits only if the call closes by 1 Mar 2027. | For the funder: when does the next call close? |
| Women TechEU | Skip | Ask first | One `stops` rule: using or slightly adapting existing technology, without advancing the technology itself, does not count as deep tech (p. 8, guideline). Lena's answer: "Built on existing AI". | Is a product already sold to four customers still below a high-fidelity MVP? Which founders are women, and what share do women own? |

What this shows:

- **These cases were already decided.** In the #form-questions-and-checks thread on the verdict
  design (10 Dec, 12:18), the team agreed a rule table with a level for each rule. The table
  decides the verdict and wins over the six questions. For Women TechEU, the deep-tech rule is
  *unclear*, so Ask first. A missing answer gives Ask first only for a hard-stop or fixable rule.
- **Knockout doesn't use that table.** It never reads `Rule.level` (`pipeline/knockout.py`,
  `prompts/knockout.md`). Claude judges every researched rule from scratch, and none of the 88
  researched rules has a level. The table itself is not in the repo yet: `Rule` has the fields
  since #14, but no saved rule fills them, and in that thread we said we would turn the table
  into the checker's data.
- **Each Lena miss follows from that:**
  - *Women TechEU:* Claude marks the deep-tech rule `stops`, so Skip. The agreed level is
    *unclear*, so Ask first.
  - *Start?Zuschuss!:* the research picked the guideline's "at most two years" rule, which
    depends on a call date it doesn't have, so it is `unclear`. The agreed table uses "first
    registered on or after 11 Jan 2025", which Lena passes. With the table, its partial rule on
    half the costs would decide (Expect less). That last step is an inference; it hasn't been run.
  - *Sage:* the research added rules that aren't in the table (equity raised, where the founders
    live), and the six questions don't ask them, so they are `missing`. The table has no such
    rule.
- **So the fix is the table, not the story.** Turn the agreed table into rule data with levels,
  and make knockout let a rule's level set its status where one is given. Rules that aren't in
  the table then can't decide. That is question 5 below for Konstantin.

| # | Step | Minutes | Before 15:45? |
|---|---|---|---|
| 0 | ~~Land `feat/score-knockout` and check knockout against Lena's story~~ Done in #29; the gate failed (above). Next: the agreed rule table as data with levels, and knockout using those levels (question 5). Then re-run the scorecard. | 45+ (estimate, with Konstantin) | only if Konstantin agrees now |
| 1 | `pipeline/snapshot.py`: run `knockout.check_programme` for each demo answer set and save the `Result`s to `results/knockout/<sha256 of answers JSON>.json` (pydantic `TypeAdapter(list[Result])`). Answer sets: Lena; Lena with GbR; Lena with a signed order; both (the landing preview's four), plus the answer key's `berlin`, `ggmbh`, `nobody-full-time`. About 7 × 5 Claude calls (Nachhaltig wirken closes with no call). Run it once with a key and commit the files. | 15 + run time | yes |
| 2 | Adapter `knockout_card(result, research) -> fake_checker.Result` with the mapping in section 3. The six programmes keep the stand-in's `decides`, deadline, programme page and better option by id. Ticked fixes: mark them `ok` and call `knockout.verdict()` again. | 20 | yes |
| 3 | `check()` in `app.py`: look up the saved run by the answers JSON; if there is one, use the adapter, else use `fake_checker.check`. Show a small "example result" badge when it's the stand-in, as the scorecard does (`app.py:199`). The templates stay the same except for step 4. | 10 | yes |
| 4 | Quote block on each card: the deciding rule's quote and place (or the closed-deadline quote), with the source link. | 15 | yes, if 0-3 are in by 15:15 |
| 5 | Tests: the adapter on a saved run, the lookup and fallback, the ticked-fix verdict. `uv run pytest`, `ruff check`. | 15 | yes |
| 6 | Make the agents button's knockout step also save its run (`agents.py:122`) so the cards pick it up after a live run. | 10 | after the demo |
| 7 | Worth applying and combining on the cards (`decide.Outcome`, `combine.Link`). They need hours, rate and chance inputs on the screen. | 45+ | after the demo |

Steps 1-5 come to about 85 minutes, plus run time. Because step 0's gate failed, they wait
until after the demo, or until knockout gives Lena's story. Until then the stage keeps the
stand-in, and the real engine is shown through the scorecard (`/scorecard`) and a saved
"Run the real agents" result.

The demo day is today (`DEMO_TODAY`, `fake_checker.py:11`) and Lena's order date is "today + 1"
(`app.py:345`), so a snapshot made today matches the stage answers JSON exactly. A snapshot made
on another day would not.

## 5. Questions for Konstantin

Only what the code doesn't answer:

1. **Who wires it?** PR #13 says knockout "replaces `pipeline/fake_checker.py` from #11 behind the
   same routes". Are you doing that, or should we? (We don't want two people building it.)
2. **Done fixes:** knockout has no input for a fix the founder has ticked. Is it OK for the
   screen to mark those `fixable` findings `ok` and call `knockout.verdict()` again, with no
   Claude call, or would you rather add an input to `check_programme`?
3. **Munich:** the research saved `open_until: None`, but its deadline fact says the current
   round has expired. So knockout won't skip it by date and Claude has to read that from the
   rules. Will you re-run the research, or should a passed round set `open_until`?
4. **Verdict names:** knockout and the screens use `apply_less`; the shared `models.Verdict` says
   `apply_reduced`, and a closed-deadline Skip would fail its "needs a deciding rule" check. Keep
   `models.Verdict` as it is, or move it to knockout's names in its own PR?
5. **The agreed rule table:** can knockout take a rule's status from its `level` (hard_stop →
   `stops`, unclear → `unclear`, fixable → `fixable`, partial → `partly`, warn →
   `check_yourself`) and leave Claude to judge only whether the answers trigger it, with rules
   outside the table unable to decide? We would write the table as rule data with levels.
