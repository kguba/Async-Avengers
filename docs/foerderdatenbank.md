# Förderdatenbank: loading funding programmes

`pipeline/foerderdatenbank.py` loads funding programmes from the [Förderdatenbank des Bundes](https://www.foerderdatenbank.de), the federal database of about 2,500 programmes from the Bund, the Länder, the EU and local authorities. It is the **Filter** step: it narrows the database down to the programmes worth scoring.

## How it works

The database has no search API of its own, so we use an [Apify actor](https://apify.com/renaissant_pedestal_8av/foerderprogramme-deutschland) that downloads the database's official XML export (about 26 MB), filters it and returns the matches as JSON. One run takes about 15 seconds.

```
search_programmes(...)  ──POST──▶  Apify actor run  ──▶  XML export, filtered  ──▶  list[Programme]
programmes_from_run(id) ──GET───▶  dataset of a finished run                    ──▶  list[Programme]
```

Each result becomes a `Programme`:

| Field | From the actor | What it holds |
|---|---|---|
| `title` | `titel` | Programme name |
| `level` | `ebene` | `Bund`, `Land`, `EU` or `Kommune` |
| `state` | `bundesland` | Land, empty for federal programmes |
| `summary` | `kurzfassung` | Short description |
| `who_is_funded` | `wer_gefoerdert` | Who may apply |
| `target_group` | `zielgruppe` | Target group, sometimes empty |
| `funding_rate` | `foerdersatz` | Funding rate as free text, sometimes empty |
| `keywords` | `stichworte` | Keywords |
| `explanation` | `erlaeuterung` | Start of the guideline text |
| `updated` | `stand` | Date of the last update |
| `source_url` | `quelle` | The programme's page in the database |

## Setup

1. Get an API token at [console.apify.com](https://console.apify.com) → Settings → API & Integrations.
2. Put it in `.env`, which git ignores:

   ```
   APIFY_TOKEN=apify_api_...
   ```

## Use it

From the command line, to look at results quickly (prints up to 10):

```bash
uv run python -m pipeline.foerderdatenbank digitalisierung handwerk
```

Output of a real run (about 15 seconds; 8 programmes contain both words, so it cost $0.024):

```
Hamburg Digital Check (Hamburg): https://www.foerderdatenbank.de/Land/Hamburg/hamburg-digital-check.xml
Brandenburgischer Innovationsgutschein (BIG-Digital) (Brandenburg): https://www.foerderdatenbank.de/Land/Brandenburg/brandenburgischer-innovationsgutschein-big-digital.xml
Horizont Handwerk ? Werkstatt-Formate im Handwerk (Baden-Wuerttemberg): https://www.foerderdatenbank.de/Land/Baden-Wuerttemberg/werkstatt-formate-im-handwerk.xml
Mittelstandsförderung (Mittelstandsrichtlinie) (Sachsen): https://www.foerderdatenbank.de/Land/Sachsen/mittelstandsfoerderung-mittelstandsrichtlinie.xml
InnoInvest (Thueringen): https://www.foerderdatenbank.de/Land/Thueringen/innoinvest.xml
Leistungssteigerung im Handwerk (Thueringen): https://www.foerderdatenbank.de/Land/Thueringen/leistungssteigerung-im-handwerk.xml
Horizont Handwerk ? Erfahrungsaustauschgruppen im Handwerk (Baden-Wuerttemberg): https://www.foerderdatenbank.de/Land/Baden-Wuerttemberg/Erfahrungsaustauschgruppen-im-Handwerk.xml
Digitalbonus Thüringen (Thueringen): https://www.foerderdatenbank.de/Land/Thueringen/digitalbonus.xml
```

From Python:

```python
from pipeline.foerderdatenbank import programmes_from_run, search_programmes

# New search: every word must appear in the programme.
programmes = search_programmes("digitalisierung", state="Bayern", max_results=5)

# Federal programmes only.
programmes = search_programmes("gründung", level="Bund")

# Results of a run that already finished, e.g. one started in the Apify console. Free.
programmes = programmes_from_run("7mfv1jZ3vjBFJBxYp")

for p in programmes:
    print(p.title, p.state, p.source_url)
```

Parameters of `search_programmes`:

| Parameter | Default | Meaning |
|---|---|---|
| `words` | `""` | Search words; a programme must contain all of them. Empty for all. |
| `state` | `""` | One Land, spelled as in the database: `Bayern`, `Hessen`, `Baden-Wuerttemberg`, `Thueringen`. |
| `level` | `""` | `Bund`, `Land`, `EU` or `Kommune`. |
| `max_results` | `20` | Upper limit. `0` returns everything. |

Programmes last updated before 2015 are always left out: they are often expired guidelines.

## Things to know

- **It costs money.** The actor charges $0.003 per programme returned: 20 results cost $0.06, the whole database about $7.50. Keep `max_results` small, and use `programmes_from_run` to read a finished run again for free.
- **Texts are cut short.** Summaries stop after 500 characters, other fields after 400, the guideline after 1,200. For the real rules, open `source_url`.
- **No deadlines or amounts.** The data has no structured deadline or grant amount, so we cannot filter by them.
- **Some characters arrive as `?`**, for example `Horizont Handwerk ? Werkstatt-Formate`.
- **Credit the source.** The data is licensed CC BY 4.0: wherever we show it, name "Förderdatenbank des Bundes" as the source.
- **Errors:** without a token it raises `RuntimeError`; if Apify rejects the request, `urllib.error.HTTPError` (401 means a wrong token).

## Tests

```bash
uv run pytest tests/test_foerderdatenbank.py
```

The tests use a fake response, so they never call Apify and cost nothing.
