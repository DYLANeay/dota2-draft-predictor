"""Tests for the tools the Oracle can call."""

import pytest

from doracle.heroes import find_hero
from doracle.tools import (
    TOOLS,
    Draft,
    best_partners,
    counters,
    hero_stats,
    list_heroes,
    predict_draft,
    rank_heroes,
    resolve_hero,
    submit_answer,
    suggest_picks,
)


def call(tool, **kwargs):
    """Run a tool the way the agent loop does: through its ToolDef."""
    return tool.function(**kwargs)


def test_tool_names():
    assert [tool.name for tool in TOOLS] == [
        "resolve_hero",
        "list_heroes",
        "hero_stats",
        "rank_heroes",
        "best_partners",
        "counters",
        "suggest_picks",
        "predict_draft",
        "submit_answer",
    ]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Lina", "Lina"),
        ("lina", "Lina"),
        ("  crystal   maiden ", "Crystal Maiden"),
        ("Antimage", "Antimage"),
        ("Anti-Mage", "Antimage"),
        ("Nature's Prophet", "Nature Prophet"),
        ("Clockwerk", "Rattletrap"),
        ("Outworld Destroyer", "Obsidian Destroyer"),
        ("Windranger", "Windrunner"),
        ("nevermore", "Shadow Fiend"),
    ],
)
def test_resolve_hero(name, expected):
    assert call(resolve_hero, name=name)["name"] == expected


def test_resolve_hero_returns_id_and_api_name():
    hero = call(resolve_hero, name="Lina")

    assert hero == {"id": 25, "name": "Lina", "api_name": "lina"}


def test_resolve_unknown_hero_returns_an_error():
    result = call(resolve_hero, name="Not A Real Hero")

    assert "error" in result
    assert "Not A Real Hero" in result["error"]


def test_list_heroes_is_sorted_and_complete():
    heroes = call(list_heroes)

    assert heroes == sorted(heroes)
    assert "Lina" in heroes
    assert len(heroes) == len(set(heroes))


def test_hero_names_have_no_stray_whitespace():
    from doracle.heroes import get_heroes

    for hero in get_heroes():
        assert hero["name"] == hero["name"].strip()
        assert "  " not in hero["name"]


def test_hero_stats_shape():
    stats = call(hero_stats, hero="Lina")

    assert stats["hero"] == "Lina"
    assert stats["games"] > 0
    assert 0.0 <= stats["win_rate"] <= 1.0
    assert 0.0 <= stats["pick_rate"] <= 1.0
    assert len(stats["best_partners"]) == 3
    assert len(stats["hardest_counters"]) == 3


def test_hero_stats_unknown_hero_raises_for_the_model():
    with pytest.raises(ValueError, match="list_heroes"):
        call(hero_stats, hero="Not A Real Hero")


def test_hero_stats_never_shows_ids():
    stats = call(hero_stats, hero="Lina")

    assert "hero_id" not in stats
    for entry in stats["best_partners"] + stats["hardest_counters"]:
        assert "hero_id" not in entry
        assert isinstance(entry["hero"], str)


def test_rank_heroes_win_rate_is_sorted():
    heroes = call(rank_heroes, metric="win_rate", limit=5)
    rates = [hero["win_rate"] for hero in heroes]

    assert len(heroes) == 5
    assert rates == sorted(rates, reverse=True)


def test_rank_heroes_lowest_first():
    heroes = call(rank_heroes, metric="avg_duration_min", limit=3, lowest=True)
    durations = [hero["avg_duration_min"] for hero in heroes]

    assert durations == sorted(durations)


def test_rank_heroes_unknown_metric():
    with pytest.raises(ValueError, match="win_rate"):
        call(rank_heroes, metric="kda")


def test_best_partners_sorted_by_synergy():
    partners = call(best_partners, hero="Lina", limit=4)
    synergies = [partner["synergy"] for partner in partners]

    assert len(synergies) == 4
    assert synergies == sorted(synergies, reverse=True)
    assert "Lina" not in [partner["hero"] for partner in partners]


def test_counters_hardest_first():
    found = call(counters, hero="Lina", limit=4)
    advantages = [counter["advantage"] for counter in found]

    assert advantages == sorted(advantages)
    assert all(advantage < 0 for advantage in advantages)


def test_draft_tools_hide_the_draft_from_the_model():
    assert list(suggest_picks.schema["parameters"]["properties"]) == ["side", "limit"]
    assert predict_draft.schema["parameters"]["properties"] == {}


def test_draft_from_payload_skips_unknown_ids():
    draft = Draft.from_payload({"radiant": [25, 9999, "x"], "dire_bans": [2], "dire": None})

    assert draft == Draft(radiant=[25], dire=[], radiant_bans=[], dire_bans=[2])
    assert draft.names()["radiant"] == ["Lina"]


def test_suggest_picks_skips_taken_and_banned_heroes():
    first = call(suggest_picks, draft=Draft(), side="radiant", limit=1)["suggestions"][0]["hero"]
    first_id = find_hero(first)["id"]

    # Lina (25) is an ally, Axe (2) an enemy, and the best hero is banned.
    draft = Draft(radiant=[25], dire=[2], dire_bans=[first_id])
    result = call(suggest_picks, draft=draft, side="radiant", limit=20)
    suggested = [suggestion["hero"] for suggestion in result["suggestions"]]

    assert len(suggested) == 20
    assert not {"Lina", "Axe", first} & set(suggested)


def test_suggest_picks_uses_the_side():
    radiant = call(suggest_picks, draft=Draft(), side="radiant", limit=20)
    dire = call(suggest_picks, draft=Draft(), side="Dire", limit=20)

    assert radiant["side"] == "radiant"
    assert dire["side"] == "dire"
    assert radiant["suggestions"] != dire["suggestions"]


def test_suggest_picks_unknown_side():
    with pytest.raises(ValueError, match="radiant"):
        call(suggest_picks, draft=Draft(), side="left")


def test_predict_draft_probabilities_sum_to_one():
    # Lina (25) and Axe (2) against Anti-Mage (1).
    result = call(predict_draft, draft=Draft(radiant=[25, 2], dire=[1]))

    assert 0.0 < result["radiant_win_probability"] < 1.0
    assert result["radiant_win_probability"] + result["dire_win_probability"] == pytest.approx(1)


def test_submit_answer_is_a_stop_tool():
    assert submit_answer.is_stop is True
    assert call(submit_answer, answer="ban Lina") == "ban Lina"


def test_tool_schemas_expose_parameters():
    schema = resolve_hero.schema

    assert schema["name"] == "resolve_hero"
    assert "name" in schema["parameters"]["properties"]
    assert schema["parameters"]["required"] == ["name"]
    assert "Nature's Prophet" in resolve_hero.description or resolve_hero.description
