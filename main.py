#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot JSON from /input/<id>.in and writes a ranked list of
at most 10 eligible game ids (visits < 25,000) most likely to reach
100,000 total visits within 30 days, surest first, to /output/<id>.out.

Method
------
For every eligible game we look at the shape of its 14 daily counts:

* one-day spikes that tower over the game's own recent level are treated
  as noise and replaced by the recent median (they fade within days);
* the growth rate is estimated from the ratio between the mean of the
  last three (robust) days and the mean of the first three active days,
  converted to a per-day rate over the span between those windows;
* staying power -- the favourites-per-visit ratio and the average
  session length -- scales the growth rate, because games players keep
  grow for longer;
* the level (recent mean) is then projected 30 days forward with that
  rate, with the rate slowly decaying, and the projected gain is
  compared with the visits still needed to reach 100,000.

The platform-wide drift (total daily visits, last days versus first
days) tells a viral week from a quiet one: in a viral week growth is
faster and more games cross, so the bar for listing a game drops and
more picks are allowed; in a flat or falling week with no game whose
projection comes close to its need, the answer is an empty list.
"""

import json
import math
import os
import sys


def median(values):
    s = sorted(values)
    n = len(s)
    if n == 0:
        return 0.0
    mid = n // 2
    if n % 2:
        return float(s[mid])
    return (s[mid - 1] + s[mid]) / 2.0


def robust_daily(daily):
    """Cut a spike episode: a day towering over the game's own recent
    median starts a burst that fades within days, so growth is judged
    on the days before it.  Returns (series, spiked_recently)."""
    d = [float(x) for x in daily]
    for idx in range(4, len(d)):
        prev = [x for x in d[max(0, idx - 5):idx] if x > 0]
        if len(prev) >= 3:
            med = median(prev)
            if med > 0 and d[idx] > 3.2 * med and d[idx] - med > 250:
                return d[:idx], idx >= len(d) - 4
    return d, False


def game_score(game, platform_boost):
    visits = game.get("visits", 0)
    if visits >= 25000:
        return None
    need = 100000.0 - visits
    daily_raw = game.get("daily_visits") or []
    if not daily_raw:
        return None
    d, spiked = robust_daily(daily_raw)
    active = [x for x in d if x > 0]
    if not active:
        return None
    fav_ratio = game.get("favorites", 0) / max(1.0, float(visits))
    session = float(game.get("avg_session_min", 0) or 0)
    age = int(game.get("days_since_release", 99) or 99)

    first_idx = next(i for i, x in enumerate(d) if x > 0)
    seg = d[first_idx:]
    head = seg[:3]
    tail = seg[-3:]
    head_mean = sum(head) / len(head)
    tail_mean = sum(tail) / len(tail)
    if head_mean <= 0:
        return None
    span = max(1.0, len(seg) - 3.0)
    ratio = tail_mean / head_mean
    g = math.exp(math.log(max(ratio, 0.05)) / span) - 1.0

    # Staying power scales how long growth can be sustained.
    quality = 0.72 + 2.6 * min(fav_ratio, 0.16) + session / 90.0
    quality = max(0.65, min(1.55, quality))

    g_eff = g * quality * platform_boost
    # Very young games with a real first audience often keep accelerating
    # even though their short history shows little measurable slope.
    if age <= 3 and len(seg) <= 4 and tail_mean >= 200:
        g_eff = max(g_eff, 0.055 * quality * platform_boost)
    # Flat but sticky games sometimes ignite late; give their growth a
    # small floor when both staying-power signals are strong.
    if abs(g) < 0.01 and fav_ratio >= 0.075 and session >= 16 and tail_mean >= 35:
        g_eff = max(g_eff, 0.028 * quality * platform_boost)
    g_eff = max(-0.04, min(0.24, g_eff))

    # Project 30 days with a slowly decaying growth rate.
    level = tail_mean
    future = 0.0
    cur = level
    rate = g_eff
    for _ in range(30):
        cur = cur * (1.0 + rate)
        future += cur
        rate *= 0.985
    proj_ratio = future / need

    # A recent spike burst fades instead of compounding.
    if spiked:
        proj_ratio *= 0.30
    # Penalise a fading tail even when the whole-window slope is positive.
    if len(seg) >= 6:
        prev3 = sum(seg[-6:-3]) / 3.0
        if prev3 > 0 and tail_mean < 0.72 * prev3:
            proj_ratio *= 0.55
    # Long-established games with only modest slope rarely ignite.
    if age > 55 and g < 0.06:
        proj_ratio *= 0.6
    # A slope measured on only a few active days is far less reliable
    # than one measured over the full window; discount it.
    proj_ratio *= 0.5 + 0.5 * min(1.0, len(seg) / 12.0)
    return proj_ratio


def rank_snapshot(snapshot):
    games = snapshot.get("games", [])
    if not games:
        return []
    # Platform drift is read from established games (visits >= 25,000):
    # their totals are large enough that single-game spikes wash out.
    est = [g for g in games if g.get("visits", 0) >= 25000] or games
    width = max(len(g.get("daily_visits") or []) for g in est)
    totals = []
    for i in range(width):
        totals.append(sum((g.get("daily_visits") or [])[i]
                          if i < len(g.get("daily_visits") or []) else 0
                          for g in est))
    if len(totals) >= 6 and sum(totals[:3]) > 0:
        drift = (sum(totals[-3:]) / 3.0) / (sum(totals[:3]) / 3.0)
    else:
        drift = 1.0
    # A week where nothing breaks out is slower and weaker still: the
    # established games shrink clearly.  Dare to answer empty.
    if drift < 0.94:
        return []
    if drift > 1.35:
        platform_boost, threshold, cap = 1.22, 0.34, 10
    elif drift > 1.12:
        platform_boost, threshold, cap = 1.10, 0.45, 9
    elif drift > 1.02:
        platform_boost, threshold, cap = 1.0, 0.55, 7
    else:
        platform_boost, threshold, cap = 0.92, 0.62, 6

    scored = []
    for game in games:
        s = game_score(game, platform_boost)
        if s is not None:
            scored.append((s, game["id"]))
    scored.sort(key=lambda t: (-t[0], t[1]))
    if not scored or scored[0][0] < 0.30:
        return []
    picks = [gid for s, gid in scored if s >= threshold][:cap]
    return picks


def main():
    in_dir = sys.argv[1] if len(sys.argv) > 1 else "/input"
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "/output"
    names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
    os.makedirs(out_dir, exist_ok=True)
    for name in names:
        case_id = name[:-3]
        with open(os.path.join(in_dir, name), "r", encoding="utf-8") as fh:
            snapshot = json.load(fh)
        picks = rank_snapshot(snapshot)
        payload = json.dumps({"ranked": picks}, separators=(",", ":"))
        with open(os.path.join(out_dir, case_id + ".out"), "w",
                  encoding="utf-8") as fh:
            fh.write(payload + "\n")


if __name__ == "__main__":
    main()
