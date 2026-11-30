# Run from code/: uv run python scripts/research_questions.py
#
# Print the numbers behind the report's research questions (2 to 11), computed
# from doracle/data/hero_stats.json and the trained model. Hero names only.

import math

from doracle import stats
from doracle.stats import hero_name as name

TOP = 5


def pct(value):
    return f"{100 * value:.1f}%"


def points(value):
    return f"{100 * value:+.1f} pts"


def header(title):
    print(f"\n## {title}")


# Q10: win rate of a hero in the games where none of its top 5 counters is an enemy.
# The pair stats only give games against each counter, so we subtract them one by
# one. A game with two of those counters is subtracted twice: an approximation.
def win_rate_without_counters(hero_id, n=5):
    entry = stats.load_stats()["heroes"][str(hero_id)]
    counters = stats.top_counters(hero_id, n)
    games = entry["picks"] - sum(c["games"] for c in counters)
    wins = entry["wins"] - sum(c["wins"] for c in counters)
    return wins / games, games, counters


# Q11: games-weighted win rate of a hero against its top 5 counters, the worst
# case once the enemy has seen it as a first pick.
def win_rate_against_counters(hero_id, n=5):
    counters = stats.top_counters(hero_id, n)
    games = sum(c["games"] for c in counters)
    return sum(c["wins"] for c in counters) / games


def main():
    data = stats.load_stats()
    meta = data["meta"]
    ids = stats.hero_ids()
    summaries = {hero_id: stats.hero_summary(hero_id) for hero_id in ids}

    header("Q1 Included matches")
    print(f"{meta['included']:,} of {meta['total']:,} matches kept, {meta['excluded']:,} excluded")
    print(f"exclusion reasons: {meta['excluded_by_reason']}")

    header("Q2 Most picked")
    for s in stats.rank_heroes("pick_rate", TOP):
        print(f"{s['hero']}: {s['games']:,} games, in {pct(s['pick_rate'])} of matches")
    least = stats.rank_heroes("pick_rate", 1, lowest=True)[0]
    print(f"least picked: {least['hero']} ({least['games']:,} games)")

    header("Q3 Highest win rate")
    for s in stats.rank_heroes("win_rate", TOP):
        print(f"{s['hero']}: {pct(s['win_rate'])} over {s['games']:,} games")
    for s in stats.rank_heroes("win_rate", 3, lowest=True):
        print(f"lowest: {s['hero']}: {pct(s['win_rate'])}")

    header("Q4 Radiant or Dire")
    n = meta["included"]
    rate = meta["radiant_wins"] / n
    margin = 1.96 * math.sqrt(rate * (1 - rate) / n)
    print(f"Radiant wins {pct(rate)} of {n:,} matches (95% CI +/- {pct(margin)})")
    gaps = sorted(summaries.values(), key=lambda s: s["radiant_win_rate"] - s["dire_win_rate"])
    for s in gaps[-3:][::-1]:
        print(f"most Radiant-sided: {s['hero']}: Radiant {pct(s['radiant_win_rate'])}, "
              f"Dire {pct(s['dire_win_rate'])}")
    for s in gaps[:3]:
        print(f"most Dire-sided: {s['hero']}: Radiant {pct(s['radiant_win_rate'])}, "
              f"Dire {pct(s['dire_win_rate'])}")

    header("Q5 Impact (model win probability shift)")
    for s in stats.rank_heroes("impact", TOP):
        print(f"{s['hero']}: {points(s['impact'])} (win rate {pct(s['win_rate'])}, "
              f"picked in {pct(s['pick_rate'])})")
    for s in stats.rank_heroes("impact", 3, lowest=True):
        print(f"most negative: {s['hero']}: {points(s['impact'])}")
    reach = sorted(summaries.values(), key=lambda s: s["impact"] * s["pick_rate"], reverse=True)
    for s in reach[:3]:
        print(f"impact x pick rate: {s['hero']}: {points(s['impact'])} in {pct(s['pick_rate'])}")

    header("Q6 Longest games")
    for s in stats.rank_heroes("avg_duration_min", TOP):
        print(f"{s['hero']}: {s['avg_duration_min']:.1f} min")

    header("Q7 Shortest games")
    for s in stats.rank_heroes("avg_duration_min", TOP, lowest=True):
        print(f"{s['hero']}: {s['avg_duration_min']:.1f} min")
    average = sum(s["avg_duration_min"] * s["games"] for s in summaries.values()) / sum(
        s["games"] for s in summaries.values())
    print(f"average over all picks: {average:.1f} min")

    header(f"Q8 Best pairs (min {stats.MIN_PAIR_GAMES:,} games)")
    pairs = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            pair = stats.synergy(a, b)
            if pair is not None:
                pairs.append((a, b, pair))
    for a, b, p in sorted(pairs, key=lambda x: x[2]["win_rate"], reverse=True)[:TOP]:
        print(f"by win rate: {name(a)} + {name(b)}: {pct(p['win_rate'])} over {p['games']:,} "
              f"games (synergy {points(p['synergy'])})")
    for a, b, p in sorted(pairs, key=lambda x: x[2]["synergy"], reverse=True)[:TOP]:
        print(f"by synergy: {name(a)} + {name(b)}: {points(p['synergy'])}, "
              f"{pct(p['win_rate'])} over {p['games']:,} games")
    for a, b, p in sorted(pairs, key=lambda x: x[2]["synergy"])[:3]:
        print(f"worst synergy: {name(a)} + {name(b)}: {points(p['synergy'])}, "
              f"{pct(p['win_rate'])} over {p['games']:,} games")

    header(f"Q9 Hardest counters (min {stats.MIN_PAIR_GAMES:,} games)")
    duels = []
    for hero in ids:
        for enemy in ids:
            duel = stats.matchup(hero, enemy) if hero != enemy else None
            if duel is not None:
                duels.append((hero, enemy, duel))
    for hero, enemy, d in sorted(duels, key=lambda x: x[2]["advantage"])[:TOP]:
        print(f"by advantage: {name(hero)} countered by {name(enemy)}: {points(d['advantage'])}, "
              f"{name(hero)} wins {pct(d['win_rate'])} of {d['games']:,} games")
    for hero, enemy, d in sorted(duels, key=lambda x: x[2]["win_rate"])[:3]:
        print(f"by raw win rate: {name(hero)} vs {name(enemy)}: {pct(d['win_rate'])} "
              f"of {d['games']:,} games")

    header("Q10 Best hero when its top 5 counters are not in the enemy team")
    rows = []
    for hero in ids:
        rate, games, counters = win_rate_without_counters(hero)
        rows.append((hero, rate, games, counters))
    for hero, rate, games, counters in sorted(rows, key=lambda r: r[1], reverse=True)[:TOP]:
        overall = summaries[hero]["win_rate"]
        names = ", ".join(name(c["hero_id"]) for c in counters)
        print(f"{name(hero)}: {pct(rate)} over {games:,} games (overall {pct(overall)}, "
              f"gain {points(rate - overall)}); counters: {names}")
    gains = sorted(rows, key=lambda r: r[1] - summaries[r[0]]["win_rate"], reverse=True)
    for hero, rate, _, _ in gains[:3]:
        print(f"biggest gain: {name(hero)}: {points(rate - summaries[hero]['win_rate'])}")

    header("Q11 Safe first picks")
    rows = []
    for hero in ids:
        s = summaries[hero]
        if s["first_pick_games"] < stats.MIN_PAIR_GAMES:
            continue
        rows.append((hero, win_rate_against_counters(hero), s))
    for hero, worst, s in sorted(rows, key=lambda r: r[1], reverse=True)[:TOP]:
        print(f"{name(hero)}: {pct(worst)} vs its top 5 counters, overall {pct(s['win_rate'])}, "
              f"as first pick {pct(s['first_pick_win_rate'])} over {s['first_pick_games']:,}")
    print("highest first-pick win rate:")
    for s in stats.rank_heroes("first_pick_win_rate", TOP):
        print(f"  {s['hero']}: {pct(s['first_pick_win_rate'])} over {s['first_pick_games']:,}")


if __name__ == "__main__":
    main()
