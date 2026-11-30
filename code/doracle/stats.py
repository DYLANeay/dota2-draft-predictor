"""Dataset statistics the Oracle answers from.

Everything here is read from data/hero_stats.json (written by
scripts/build_dataset.py) and from the trained win predictor. The LLM never
answers from its own Dota 2 knowledge: the data is from 2020.
"""

import json
import math
import os
from functools import lru_cache

from doracle.heroes import get_heroes_by_id
from doracle.predictor import WEIGHTS_PATH, WinPredictor

package_directory = os.path.dirname(os.path.abspath(__file__))
STATS_PATH = os.path.join(package_directory, "data", "hero_stats.json")

# Pairs (allies or enemies) seen in fewer games are ignored: their win rate is too noisy.
MIN_PAIR_GAMES = 1000

# Metrics rank_heroes can sort on, all keys of hero_summary.
RANK_METRICS = ("win_rate", "pick_rate", "avg_duration_min", "impact", "first_pick_win_rate")


@lru_cache(maxsize=1)
def load_stats() -> dict:
    """The aggregated archive statistics."""
    with open(STATS_PATH) as fp:
        return json.load(fp)


@lru_cache(maxsize=1)
def get_predictor() -> WinPredictor:
    """The trained logistic regression."""
    return WinPredictor.load(WEIGHTS_PATH)


def sigmoid(z: float) -> float:
    return 1.0 / (1.0 + math.exp(-z))


def hero_ids() -> list[int]:
    """Ids of every hero that appears in the data."""
    return sorted(int(hero_id) for hero_id in load_stats()["heroes"])


def hero_name(hero_id: int) -> str:
    return get_heroes_by_id()[int(hero_id)]["name"]


def win_rate(hero_id: int) -> float:
    entry = load_stats()["heroes"][str(hero_id)]
    return entry["wins"] / entry["picks"]


def impact(hero_id: int) -> float:
    """Change in predicted win probability when the hero joins an even draft.

    It reads the hero's weight in the trained model: positive = the hero makes
    its team more likely to win, whoever else is in the draft.
    """
    predictor = get_predictor()
    return sigmoid(predictor.bias + predictor.weights[hero_id]) - sigmoid(predictor.bias)


def hero_summary(hero_id: int) -> dict | None:
    """Overall statistics of one hero, None if the hero is not in the data."""
    stats = load_stats()
    entry = stats["heroes"].get(str(hero_id))
    if entry is None:
        return None

    first = stats["first_pick"].get(str(hero_id), {"count": 0, "wins": 0})

    return {
        "hero": hero_name(hero_id),
        "games": entry["picks"],
        "win_rate": entry["wins"] / entry["picks"],
        "pick_rate": entry["picks"] / stats["meta"]["included"],
        "avg_duration_min": entry["duration_sum"] / entry["duration_count"] / 60,
        "radiant_win_rate": entry["radiant_wins"] / entry["radiant_picks"],
        "dire_win_rate": entry["dire_wins"] / entry["dire_picks"],
        "first_pick_games": first["count"],
        "first_pick_win_rate": first["wins"] / first["count"] if first["count"] else None,
        "impact": impact(hero_id),
    }


def rank_heroes(metric: str, limit: int = 5, lowest: bool = False) -> list[dict]:
    """Heroes sorted on one hero_summary metric, highest first unless lowest is set."""
    if metric not in RANK_METRICS:
        raise ValueError(f"unknown metric {metric!r}, expected one of {RANK_METRICS}")

    summaries = [hero_summary(hero_id) for hero_id in hero_ids()]
    summaries = [s for s in summaries if s[metric] is not None]
    summaries.sort(key=lambda s: s[metric], reverse=not lowest)

    return summaries[:limit]


def synergy(hero_a: int, hero_b: int) -> dict | None:
    """How two heroes do on the same team, None below MIN_PAIR_GAMES.

    "synergy" is the pair's win rate minus what their two individual win rates
    predict (0.5 + both deviations from 0.5): positive = better together.
    """
    key = f"{min(hero_a, hero_b)}:{max(hero_a, hero_b)}"
    entry = load_stats()["pair_synergy"].get(key)
    if entry is None or entry["count"] < MIN_PAIR_GAMES:
        return None

    rate = entry["wins"] / entry["count"]
    expected = win_rate(hero_a) + win_rate(hero_b) - 0.5

    return {"games": entry["count"], "wins": entry["wins"], "win_rate": rate,
            "synergy": rate - expected}


def matchup(hero: int, enemy: int) -> dict | None:
    """How hero does against enemy, None below MIN_PAIR_GAMES.

    "advantage" is hero's win rate against enemy minus what their individual
    win rates predict: negative = enemy counters hero.
    """
    entry = load_stats()["pair_counter"].get(f"{hero}:{enemy}")
    if entry is None or entry["count"] < MIN_PAIR_GAMES:
        return None

    rate = entry["a_wins"] / entry["count"]
    expected = 0.5 + win_rate(hero) - win_rate(enemy)

    return {"games": entry["count"], "wins": entry["a_wins"], "win_rate": rate,
            "advantage": rate - expected}


def best_partners(hero_id: int, limit: int = 5) -> list[dict]:
    """Allies with the highest synergy with hero_id."""
    partners = []
    for other in hero_ids():
        pair = synergy(hero_id, other) if other != hero_id else None
        if pair is not None:
            partners.append({"hero_id": other, **pair})

    partners.sort(key=lambda p: p["synergy"], reverse=True)
    return partners[:limit]


def top_counters(hero_id: int, limit: int = 5) -> list[dict]:
    """Enemies hero_id does worst against, hardest counter first.

    Each entry is the matchup seen from hero_id ("win_rate" is hero_id's win
    rate against that enemy).
    """
    counters = []
    for enemy in hero_ids():
        duel = matchup(hero_id, enemy) if enemy != hero_id else None
        if duel is not None:
            counters.append({"hero_id": enemy, **duel})

    counters.sort(key=lambda c: c["advantage"])
    return counters[:limit]


def draft_win_probability(allies: list[int], enemies: list[int]) -> float:
    """Model probability that the allies beat the enemies, ignoring the side."""
    weights = get_predictor().weights
    z = sum(weights[h] for h in allies) - sum(weights[h] for h in enemies)
    return sigmoid(z)


def side_bonus(hero_id: int, side: str | None) -> float:
    """How much better the hero does on that side than overall (0 if no side)."""
    if side not in ("radiant", "dire"):
        return 0.0

    entry = load_stats()["heroes"][str(hero_id)]
    return entry[f"{side}_wins"] / entry[f"{side}_picks"] - win_rate(hero_id)


def suggest_picks(allies: list[int], enemies: list[int], unavailable: list[int] = (),
                  limit: int = 5, side: str | None = None) -> list[dict]:
    """Best heroes to add to the allies' draft.

    score = model win probability with the hero added
            + its synergy with each ally + its advantage against each enemy
            + its side bonus when the allies' side ("radiant"/"dire") is known.
    The model only knows how strong each hero is on its own; the pair and side
    stats add who it plays well with and against, and where.
    """
    taken = set(allies) | set(enemies) | set(unavailable)

    suggestions = []
    for candidate in hero_ids():
        if candidate in taken:
            continue

        probability = draft_win_probability([*allies, candidate], enemies)
        pairs = [synergy(candidate, ally) for ally in allies]
        duels = [matchup(candidate, enemy) for enemy in enemies]
        synergy_sum = sum(p["synergy"] for p in pairs if p is not None)
        advantage_sum = sum(d["advantage"] for d in duels if d is not None)
        bonus = side_bonus(candidate, side)

        suggestions.append({
            "hero_id": candidate,
            "score": probability + synergy_sum + advantage_sum + bonus,
            "model_win_probability": probability,
            "synergy_with_allies": synergy_sum,
            "advantage_vs_enemies": advantage_sum,
            "side_bonus": bonus,
        })

    suggestions.sort(key=lambda s: s["score"], reverse=True)
    return suggestions[:limit]
