"""Funding programmes from the Förderdatenbank des Bundes (foerderdatenbank.de, CC BY 4.0).

An Apify actor reads the database's official XML export and filters it. Its texts are shortened,
so the full rules have to be read from `source_url`.
"""

import json
import os
import sys
import urllib.request
from dataclasses import dataclass

API = "https://api.apify.com/v2"
ACTOR = "renaissant_pedestal_8av~foerderprogramme-deutschland"


@dataclass
class Programme:
    title: str
    level: str  # Bund, Land, EU or Kommune
    state: str
    summary: str
    who_is_funded: str
    target_group: str
    funding_rate: str
    keywords: str
    explanation: str
    updated: str
    source_url: str


def search_programmes(
    words: str = "", state: str = "", level: str = "", max_results: int = 20
) -> list[Programme]:
    """Run the actor and return the programmes that contain all `words`.

    `state` is spelled as in the database, e.g. "Bayern" or "Baden-Wuerttemberg". The actor
    charges per programme returned, so keep `max_results` small; 0 returns all of about 2,500.
    """
    run_input = {
        "suche": words,
        "bundesland": state,
        "ebene": level,
        "nurAktuelle": True,
        "maxResults": max_results,
    }
    items = _call(f"/acts/{ACTOR}/run-sync-get-dataset-items", run_input)
    return [_programme(item) for item in items]


def programmes_from_run(run_id: str) -> list[Programme]:
    """Programmes from a finished run. Reading a run again costs nothing."""
    return [_programme(item) for item in _call(f"/actor-runs/{run_id}/dataset/items")]


def _call(path: str, body: dict | None = None):
    token = os.environ.get("APIFY_TOKEN")
    if not token:
        raise RuntimeError("No Apify token found. Set APIFY_TOKEN in .env.")
    request = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    # A synchronous run may take up to Apify's limit of 300 seconds.
    with urllib.request.urlopen(request, timeout=310) as response:
        return json.load(response)


def _programme(item: dict) -> Programme:
    return Programme(
        title=item["titel"],
        level=item["ebene"],
        state=item["bundesland"],
        summary=item["kurzfassung"],
        who_is_funded=item["wer_gefoerdert"],
        target_group=item["zielgruppe"],
        funding_rate=item["foerdersatz"],
        keywords=item["stichworte"],
        explanation=item["erlaeuterung"],
        updated=item["stand"],
        source_url=item["quelle"],
    )


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    for programme in search_programmes(" ".join(sys.argv[1:]), max_results=10):
        print(f"{programme.title} ({programme.state or programme.level}): {programme.source_url}")
