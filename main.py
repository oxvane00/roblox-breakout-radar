#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one JSON snapshot of Roblox game records from stdin and writes a
ranked shortlist of game ids to stdout, one per line.

A game is a breakout candidate when it is small (under 25,000 total visits)
and genuinely climbing: its daily visits rise across the last two weeks,
the rise is spread over many days rather than one spike, players favourite
it and stay in it. The shortlist is adaptive: only games whose evidence
clears a threshold are listed, so a week with no breakout yields a short
list (or none) instead of a confident-looking long one.

Input:  a JSON array of game records, or an object holding the array under
        "games" / "snapshot" / "data" / "records" / "items". Each record
        carries the game's id, name, creator, total visits, favourites,
        average session length, days since release and the last two weeks
        of daily visits. Field names are matched case- and
        underscore-insensitively (snake_case and camelCase both work).
Output: game ids, best first, one per line.

Standard library only. No network, no randomness, no clock.
"""

import json
import math
import sys

MAX_VISITS = 25000          # only games below this may be listed
MAX_OUTPUT = 50             # cap on the shortlist
THRESHOLD = 4.0             # minimum score to be listed


def _norm_key(key):
    return str(key).lower().replace("_", "").replace("-", "")


def pick(record, *names):
    """Return the first present field among `names`, matched loosely."""
    if not isinstance(record, dict):
        return None
    table = {_norm_key(k): v for k, v in record.items()}
    for name in names:
        value = table.get(_norm_key(name))
        if value is not None:
            return value
    return None


def _number(value, default=None):
    try:
        if value is None or isinstance(value, bool):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _daily_series(value):
    """Normalise the daily-visits field to a list of floats, oldest first."""
    if isinstance(value, list):
        series = [_number(v) for v in value]
        return [v for v in series if v is not None]
    if isinstance(value, dict):
        try:
            keys = sorted(value.keys(), key=lambda k: str(k))
            series = [_number(value[k]) for k in keys]
            return [v for v in series if v is not None]
        except (TypeError, ValueError):
            return []
    return []


def _mean(values):
    return sum(values) / len(values) if values else 0.0


def _slope(values):
    """Least-squares slope per day, normalised by the series mean."""
    n = len(values)
    if n < 3:
        return 0.0
    mean_y = _mean(values)
    mean_x = (n - 1) / 2.0
    num = sum((i - mean_x) * (v - mean_y) for i, v in enumerate(values))
    den = sum((i - mean_x) ** 2 for i in range(n))
    if den == 0 or mean_y <= 0:
        return 0.0
    return (num / den) / mean_y


def score_game(game):
    """Score one game. Returns None when it cannot be a candidate."""
    visits = _number(pick(game, "visits", "total_visits", "totalvisits",
                          "place_visits", "visit_count", "total"))
    if visits is None or visits <= 0 or visits >= MAX_VISITS:
        return None
    daily = _daily_series(pick(game, "daily_visits", "dailyvisits",
                               "visits_daily", "visits_last_14_days",
                               "last_14_days", "history", "visits_history",
                               "daily", "daily_visit_counts"))
    if len(daily) < 3:
        return None
    daily = daily[-14:]

    first = _mean(daily[:4])
    last = _mean(daily[-4:])
    total = sum(daily)
    mean = _mean(daily)

    # Growth: recent level vs the early baseline, capped at 20x.
    growth = last / max(first, 1.0)
    g = min(math.log(max(growth, 1.0)), math.log(20.0)) / math.log(20.0)

    # Trend: sustained slope over the fortnight. Only a rising slope
    # scores; flat or falling series get nothing here.
    trend = max(0.0, min(1.0, _slope(daily) * 7.0))
    t = trend

    # Consistency: how many of the last 7 days sit clearly above the early
    # baseline (25% above it). Noise around a flat baseline scores ~0.
    recent = daily[-7:]
    baseline = max(first, 1.0) * 1.25
    c = sum(1 for v in recent if v > baseline) / len(recent)

    # Level: absolute recent traction, saturating around 500 visits a day.
    level = min(math.log1p(max(last, 0.0)) / math.log1p(500.0), 1.0)

    # Favourites per visit, saturating around 5%.
    favs = _number(pick(game, "favorites", "favourites", "favorite_count",
                        "favourites_count", "favorites_count", "favorited"),
                   0.0)
    fav_rate = min(max(favs, 0.0) / visits / 0.05, 1.0)

    # Session length, unit-agnostic (seconds or minutes), log scale.
    session = _number(pick(game, "avg_session_length",
                           "average_session_length", "session_length",
                           "avg_session", "session_time",
                           "average_session"), 0.0)
    session_score = min(math.log1p(max(session, 0.0)) / math.log1p(600.0), 1.0)

    # Spike penalty: one day carrying the fortnight is a spike, not growth.
    spike_share = max(daily) / total if total > 0 else 0.0
    spike = max(0.0, spike_share - 0.35) * 2.0

    score = (3.0 * g + 2.0 * t + 1.5 * c + 1.5 * level
             + 1.0 * fav_rate + 0.5 * session_score - 2.0 * spike)

    # Age: young and climbing is the classic breakout; old and climbing is
    # a revival and still counts, just a little less.
    age = _number(pick(game, "days_since_release", "dayssincerelease",
                       "age_days", "age", "days_old", "days",
                       "days_since_created"), 30.0)
    if age is not None:
        age_factor = 1.0 if age <= 30 else max(0.8, 1.0 - (age - 30) / 1500.0)
        score *= age_factor
    return score


def main():
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else []
    except (ValueError, OSError):
        return 0
    if isinstance(data, dict):
        games = None
        for key in ("games", "snapshot", "data", "records", "items"):
            if isinstance(data.get(key), list):
                games = data[key]
                break
        if games is None:
            return 0
    elif isinstance(data, list):
        games = data
    else:
        return 0

    scored = []
    for game in games:
        game_id = pick(game, "id", "game_id", "place_id", "universe_id",
                       "asset_id")
        if game_id is None:
            continue
        score = score_game(game)
        if score is None:
            continue
        scored.append((score, str(game_id)))
    scored.sort(key=lambda item: (-item[0], item[1]))

    out = [gid for score, gid in scored if score >= THRESHOLD][:MAX_OUTPUT]
    if out:
        sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
