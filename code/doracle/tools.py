"""Tools the Oracle can call while answering a question.

Every number comes from the match archive (doracle.stats) or the trained win
predictor, never from the LLM's own Dota 2 knowledge. A tool that gets a bad
argument raises ValueError: the agent loop sends the message back to the model,
which fixes its call.
"""

from dataclasses import dataclass, field

from llm_interaction import ToolContext, tool

from doracle import stats
from doracle.heroes import find_hero, get_heroes, get_heroes_by_id

DRAFT_KEYS = ("radiant", "dire", "radiant_bans", "dire_bans")


@dataclass
class Draft:
    """The draft on the web page, as hero ids. Tools get it through ToolContext."""

    radiant: list[int] = field(default_factory=list)
    dire: list[int] = field(default_factory=list)
    radiant_bans: list[int] = field(default_factory=list)
    dire_bans: list[int] = field(default_factory=list)

    @staticmethod
    def from_payload(payload: dict) -> "Draft":
        """Build the draft from the /api/ask JSON, skipping unknown hero ids."""
        known = get_heroes_by_id()

        def ids(key):
            value = payload.get(key)
            if not isinstance(value, list):
                return []
            return [hero_id for hero_id in value if isinstance(hero_id, int) and hero_id in known]

        return Draft(*(ids(key) for key in DRAFT_KEYS))

    def names(self) -> dict[str, list[str]]:
        """The same draft with hero names, for the prompt."""
        return {key: [stats.hero_name(h) for h in getattr(self, key)] for key in DRAFT_KEYS}


def _hero_id(name: str) -> int:
    hero = find_hero(name)
    if hero is None:
        raise ValueError(f"unknown hero: {name!r}. Call list_heroes to see the roster.")
    return hero["id"]


def _limit(limit: int) -> int:
    return max(1, min(limit, 20))


def _rounded(entry: dict) -> dict:
    """Round floats so the LLM reads 0.523 instead of 0.5231849."""
    return {key: round(value, 3) if isinstance(value, float) else value
            for key, value in entry.items()}


def _with_name(entry: dict) -> dict:
    """Replace hero_id by the hero name: answers never show ids."""
    entry = dict(entry)
    hero_id = entry.pop("hero_id")
    return _rounded({"hero": stats.hero_name(hero_id), **entry})


@tool
def resolve_hero(name: str) -> dict:
    """Resolve a hero name to the entry the application uses.

    Accepts the names players write, including older ones.

    Args:
        name: Hero name as written by the user, e.g. "Nature's Prophet".
    """
    hero = find_hero(name)
    if hero is None:
        return {"error": f"unknown hero: {name!r}. Call list_heroes to see the roster."}

    return {"id": hero["id"], "name": hero["name"], "api_name": hero["api_name"]}


@tool
def list_heroes() -> list[str]:
    """List every hero name in the roster."""
    return sorted(hero["name"] for hero in get_heroes())


@tool
def hero_stats(hero: str) -> dict:
    """Statistics of one hero in the match archive.

    Games played, win rate, pick rate (share of matches it is in), average game
    length, win rate per side and as a team's first pick, model impact, plus
    its 3 best partners and its 3 hardest counters.

    Args:
        hero: Hero name, e.g. "Crystal Maiden".
    """
    hero_id = _hero_id(hero)
    summary = stats.hero_summary(hero_id)
    if summary is None:
        raise ValueError(f"{stats.hero_name(hero_id)} does not appear in the match archive.")

    return {
        **_rounded(summary),
        "best_partners": [_with_name(p) for p in stats.best_partners(hero_id, 3)],
        "hardest_counters": [_with_name(c) for c in stats.top_counters(hero_id, 3)],
    }


@tool
def rank_heroes(metric: str, limit: int = 5, lowest: bool = False) -> list[dict]:
    """Rank all heroes on one statistic of the match archive (all ranked games).

    Use it for "highest win rate", "most picked", "longest games", "biggest impact".

    Args:
        metric: One of "win_rate", "pick_rate", "avg_duration_min", "impact"
            (change in model win probability the hero brings) or
            "first_pick_win_rate".
        limit: How many heroes to return (default 5).
        lowest: True to get the lowest values first (e.g. shortest games).
    """
    return [_rounded(s) for s in stats.rank_heroes(metric, _limit(limit), lowest)]


@tool
def best_partners(hero: str, limit: int = 5) -> list[dict]:
    """Heroes that play best on the same team as a hero.

    "synergy" is how much the pair's win rate beats what the two heroes' own
    win rates predict (0.05 = 5 points better together).

    Args:
        hero: Hero name, e.g. "Lina".
        limit: How many partners to return (default 5).
    """
    return [_with_name(p) for p in stats.best_partners(_hero_id(hero), _limit(limit))]


@tool
def counters(hero: str, limit: int = 5) -> list[dict]:
    """Heroes that counter a hero: good picks against it.

    For each counter, "win_rate" is the given hero's win rate against it and
    "advantage" how far below expectation that is (-0.03 = 3 points worse).

    Args:
        hero: Hero name, e.g. "Lina".
        limit: How many counters to return (default 5).
    """
    return [_with_name(c) for c in stats.top_counters(_hero_id(hero), _limit(limit))]


@tool
def suggest_picks(draft: ToolContext[Draft], side: str, limit: int = 5) -> dict:
    """Best next picks for one team, from the draft on the web page.

    Use it for "what should I draft now?" and "I have last pick". Picked and
    banned heroes are skipped. score = model win probability with the hero
    added + its synergy with the allies + its advantage against the enemies +
    its side bonus (some heroes win far more on one side).

    Args:
        side: The team that picks, "radiant" or "dire".
        limit: How many suggestions to return (default 5).
    """
    side = side.strip().lower()
    if side not in ("radiant", "dire"):
        raise ValueError(f'side must be "radiant" or "dire", not {side!r}.')

    other = "dire" if side == "radiant" else "radiant"
    allies, enemies = getattr(draft, side), getattr(draft, other)
    banned = draft.radiant_bans + draft.dire_bans
    picks = stats.suggest_picks(allies, enemies, banned, _limit(limit), side)

    return {
        "side": side,
        "current_win_probability": round(stats.draft_win_probability(allies, enemies), 3),
        "suggestions": [_with_name(p) for p in picks],
    }


@tool
def predict_draft(draft: ToolContext[Draft]) -> dict:
    """Model win probability of the draft on the web page (picks so far)."""
    probability = stats.get_predictor().predict(draft.radiant, draft.dire)

    return {"radiant_win_probability": round(probability, 3),
            "dire_win_probability": round(1 - probability, 3)}


@tool(stop=True)
def submit_answer(answer: str) -> str:
    """Submit the final reply to the user. Always call this when you are done.

    Args:
        answer: The complete answer, as plain text.
    """
    return answer


TOOLS = [
    resolve_hero,
    list_heroes,
    hero_stats,
    rank_heroes,
    best_partners,
    counters,
    suggest_picks,
    predict_draft,
    submit_answer,
]
