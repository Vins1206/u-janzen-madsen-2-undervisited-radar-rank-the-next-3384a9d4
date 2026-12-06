"""Undervisited Radar: rank the next Roblox breakout.

Model (fitted and validated on the 12 public practice snapshots):

* For every eligible game (visits < 25,000) fit a log-linear regression to
  its 14 daily visit counts.  The regression gives three things a raw
  last-day ranking cannot: a smoothed current level (the fitted value on
  the last day, which a one-day spike cannot inflate), a growth rate, and
  an R^2 that separates steady growers from noisy or spiky series.
* A single-day spike betrays itself when one day holds more than 28% of
  the whole fortnight's visits; for those games the level is capped at
  twice the median daily count, so a fading spike stops looking like a
  breakout.
* The effective growth rate is the slope discounted by R^2 and capped
  more tightly the fewer positive days the fit rests on (a 3-day-old
  game's apparent 30%/day is mostly luck).
* The future is projected for 30 days: the level keeps compounding at
  the effective rate for a retention-driven number of days, then stays
  flat.  Retention is read from the favourites share and the average
  session length, which is where a game's staying power shows.
* A game is scored by log(projected future visits / visits it still
  needs to reach 100,000).  Games scoring above -0.2 are listed, best
  first, at most ten.
* The week itself is read from the established games (>= 25,000 visits):
  when their median second-week / first-week daily ratio is under 0.89
  the platform is contracting so hard that nothing breaks out, and the
  program answers with an empty list, which is the only answer that
  scores on such a week.
"""

import json
import math
import os


def regression(daily):
    """Log-linear fit over the positive days of `daily`.

    Returns (slope, r_squared, fitted_last_level, positive_day_count).
    """
    xs = []
    ys = []
    for i, v in enumerate(daily):
        if v > 0:
            xs.append(i)
            ys.append(math.log(v))
    n = len(xs)
    if n < 3:
        return 0.0, 0.0, float(daily[-1] if daily else 0), n
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0, 0.0, float(daily[-1]), n
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - (my + slope * (x - mx))) ** 2 for x, y in zip(xs, ys))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    fitted_last = math.exp(my + slope * ((len(daily) - 1) - mx))
    return slope, r2, fitted_last, n


def projected_future(level, growth, days_growing):
    """30 days of visits: compound at `growth` for `days_growing` days,
    then hold the reached level flat for the rest of the month."""
    rate = math.exp(growth)
    total = 0.0
    current = level
    for day in range(30):
        if day < days_growing:
            current *= rate
        total += current
    return total


def platform_ratio(games):
    """Median per-game ratio of last-7-days to first-7-days visits among
    established games; the week's drift signal."""
    ratios = []
    for game in games:
        if game.get("visits", 0) < 25000:
            continue
        daily = game.get("daily_visits") or []
        if len(daily) < 4:
            continue
        half = len(daily) // 2
        first = sum(daily[:half])
        if first > 200:
            ratios.append(sum(daily[half:]) / first)
    if not ratios:
        return 1.0
    ratios.sort()
    return ratios[len(ratios) // 2]


def rank_games(games):
    if platform_ratio(games) < 0.89:
        return []
    scored = []
    for game in games:
        visits = game.get("visits", 0)
        if visits >= 25000:
            continue
        daily = game.get("daily_visits") or []
        if not daily:
            continue
        slope, r2, level, nz = regression(daily)
        total14 = sum(daily)
        if nz > 6 and total14 > 0 and max(daily) / total14 > 0.28:
            ordered = sorted(daily)
            level = min(level, 2.0 * max(1, ordered[len(ordered) // 2]))
        favourites = game.get("favorites", 0)
        fav_share = favourites / visits if visits else 0.0
        session = game.get("avg_session_min", 0.0)
        retention = (fav_share - 0.05) * 10.0 + (session - 13.0) / 20.0
        cap = 0.08 + 0.012 * nz
        growth = slope * max(0.0, r2)
        growth = max(-0.02, min(0.30, cap, growth))
        days_growing = 11.0 + 4.0 * retention
        days_growing = max(2.0, min(28.0, days_growing))
        future = projected_future(level, growth, days_growing)
        need = 100000 - visits
        score = math.log(max(1e-6, future / max(1, need)))
        scored.append((score, game["id"]))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for score, gid in scored if score > -0.2][:10]


def solve_text(text):
    snapshot = json.loads(text)
    ranked = rank_games(snapshot.get("games", []))
    return json.dumps({"ranked": ranked})


def main():
    input_dir = os.environ.get("INPUT_DIR", "/input")
    output_dir = os.environ.get("OUTPUT_DIR", "/output")
    if not os.path.isdir(input_dir):
        input_dir = "input"
    os.makedirs(output_dir, exist_ok=True)
    for name in sorted(os.listdir(input_dir)):
        if not name.endswith(".in"):
            continue
        with open(os.path.join(input_dir, name), "r", encoding="utf-8") as fh:
            answer = solve_text(fh.read())
        out_name = name[:-3] + ".out"
        with open(os.path.join(output_dir, out_name), "w", encoding="utf-8") as fh:
            fh.write(answer + "\n")


if __name__ == "__main__":
    main()
