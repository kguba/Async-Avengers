import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from pipeline import extract
from pipeline.extract import ExtractionStopped, TypedRequirement, TypedRequirements
from pipeline.models import Rule

QUOTE_1 = "Antragsberechtigt sind Existenzgründer, die eine gewerbliche Existenz gründen."
QUOTE_2 = "Der Antrag ist vor Beginn des Vorhabens zu stellen."


def text(value, *citations):
    return SimpleNamespace(type="text", text=value, citations=list(citations) or None)


def page(quote, start, end):
    return SimpleNamespace(
        type="page_location", cited_text=quote, start_page_number=start, end_page_number=end
    )


def message(content, stop_reason="end_turn", stop_details=None, parsed_output=None):
    return SimpleNamespace(
        content=content,
        stop_reason=stop_reason,
        stop_details=stop_details,
        parsed_output=parsed_output,
    )


CITED_ANSWER = message(
    [
        text("- "),
        text("The applicant founds a commercial business.", page(QUOTE_1, 1, 2)),
        text("\n- "),
        text("Apply before the project starts.", page(QUOTE_2, 2, 3)),
        text("\n"),
    ]
)

TYPED_ANSWER = message(
    [],
    parsed_output=TypedRequirements(
        requirements=[
            TypedRequirement(
                number=1, requirement="You found a business.", question=1, excerpt=QUOTE_1
            ),
            TypedRequirement(
                number=2, requirement="Apply before you start.", question=6, excerpt=QUOTE_2
            ),
        ]
    ),
)


def fake_client(cited=CITED_ANSWER, typed=TYPED_ANSWER):
    client = MagicMock()
    stream = client.beta.messages.stream.return_value.__enter__.return_value
    stream.get_final_message.return_value = cited
    client.beta.messages.parse.return_value = typed
    return client


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "rules.txt"
    path.write_text(f"{QUOTE_1}\n{QUOTE_2}\n")
    return path


def test_quotes_and_pages_come_from_the_citations(source):
    rules = extract.extract_rules(fake_client(), "kfw-startgeld", source)

    assert [r.quote for r in rules] == [QUOTE_1, QUOTE_2]
    assert [r.place for r in rules] == ["p. 1", "p. 2"]
    assert [r.question for r in rules] == [1, 6]
    assert [r.id for r in rules] == ["kfw-startgeld-01", "kfw-startgeld-02"]


def test_typing_call_gets_quotes_as_plain_text_not_cited_blocks(source):
    client = fake_client()
    extract.extract_rules(client, "kfw-startgeld", source)

    content = client.beta.messages.parse.call_args.kwargs["messages"][0]["content"]
    assert isinstance(content, str)
    assert QUOTE_1 in content and QUOTE_2 in content


def test_requirement_with_several_citations_keeps_every_quote(source):
    cited = message(
        [text("- "), text("Founded recently.", page(QUOTE_1, 1, 2), page(QUOTE_2, 3, 5))]
    )
    typed = message(
        [],
        parsed_output=TypedRequirements(
            requirements=[
                TypedRequirement(
                    number=1,
                    requirement="Founded recently.",
                    question=2,
                    excerpt=f"{QUOTE_1} […] {QUOTE_2}",
                )
            ]
        ),
    )
    [rule] = extract.extract_rules(fake_client(cited, typed), "kfw-startgeld", source)

    assert rule.quote == f"{QUOTE_1} […] {QUOTE_2}"
    assert rule.place == "pp. 1, 3, 4"


def one_rule_answer(cited_text, excerpt):
    cited = message([text("- "), text("Apply early.", page(cited_text, 2, 3))])
    typed = message(
        [],
        parsed_output=TypedRequirements(
            requirements=[
                TypedRequirement(number=1, requirement="Apply early.", question=6, excerpt=excerpt)
            ]
        ),
    )
    return fake_client(cited, typed)


# A cited chunk can start at the page header and carry the PDF's line breaks and bullet glyphs.
RAW_CHUNK = "Stand: 18.06.2026 \r\nSeite 2 von 6 \r\n\uf0b7 " + QUOTE_2.replace(" des ", "\r\ndes ")


def test_quote_is_trimmed_to_the_excerpt_that_states_the_rule(source):
    [rule] = extract.extract_rules(one_rule_answer(RAW_CHUNK, QUOTE_2), "kfw-startgeld", source)

    assert rule.quote == QUOTE_2


def test_excerpt_not_in_the_cited_text_keeps_the_whole_cleaned_quote(source, capsys):
    client = one_rule_answer(RAW_CHUNK, "Words Claude wrote itself.")
    [rule] = extract.extract_rules(client, "kfw-startgeld", source)

    assert rule.quote == f"Stand: 18.06.2026 Seite 2 von 6 {QUOTE_2}"
    assert "Words Claude wrote itself." in capsys.readouterr().err


def test_requirement_without_a_citation_is_dropped(source, capsys):
    cited = message([text("- "), text("Cited.", page(QUOTE_1, 1, 2)), text("\n- Not cited.")])
    typed = message(
        [],
        parsed_output=TypedRequirements(
            requirements=[
                TypedRequirement(number=1, requirement="Cited.", question=1, excerpt=QUOTE_1)
            ]
        ),
    )
    rules = extract.extract_rules(fake_client(cited, typed), "kfw-startgeld", source)

    assert [r.quote for r in rules] == [QUOTE_1]
    assert "Not cited." in capsys.readouterr().err


@pytest.mark.parametrize("refused_call", ["cited", "typed"])
def test_refusal_stops_extraction(source, refused_call):
    refusal = message(
        [],
        stop_reason="refusal",
        stop_details=SimpleNamespace(category="cyber", explanation="Declined."),
    )
    client = fake_client(**{refused_call: refusal})

    with pytest.raises(ExtractionStopped, match="Declined."):
        extract.extract_rules(client, "kfw-startgeld", source)


def test_typing_call_that_skips_a_requirement_is_rejected(source):
    typed = message(
        [],
        parsed_output=TypedRequirements(
            requirements=[
                TypedRequirement(number=1, requirement="Only one.", question=1, excerpt=QUOTE_1)
            ]
        ),
    )
    with pytest.raises(ExtractionStopped, match="1 of 2"):
        extract.extract_rules(fake_client(typed=typed), "kfw-startgeld", source)


def test_cli_saves_rules_that_validate(source, tmp_path, monkeypatch):
    monkeypatch.setattr(extract, "RULES_DIR", tmp_path / "rules")
    monkeypatch.setattr(extract.anthropic, "Anthropic", lambda: fake_client())

    extract.main(["kfw-startgeld", str(source)])

    saved = json.loads((tmp_path / "rules" / "kfw-startgeld.json").read_text())
    rules = [Rule.model_validate(r) for r in saved]
    assert [r.quote for r in rules] == [QUOTE_1, QUOTE_2]


def test_cli_saves_nothing_on_refusal(source, tmp_path, monkeypatch):
    refusal = message([], stop_reason="refusal", stop_details=None)
    monkeypatch.setattr(extract, "RULES_DIR", tmp_path / "rules")
    monkeypatch.setattr(extract.anthropic, "Anthropic", lambda: fake_client(cited=refusal))

    with pytest.raises(SystemExit, match="Nothing saved"):
        extract.main(["kfw-startgeld", str(source)])
    assert not (tmp_path / "rules").exists()
