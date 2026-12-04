# Undervisited Radar

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/Vins1206/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/Vins1206/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

An offline forecaster that ranks the next Roblox breakout from a single
snapshot. For each test it reads one snapshot JSON from `/input/<id>.in`
and writes `{"ranked": [...]}` with at most 10 eligible game ids
(total visits under 25,000), surest first, to `/output/<id>.out`.

How it works:

- One-day spike bursts that tower over a game's own recent median are
  cut away — they fade within days instead of compounding.
- Growth is estimated from the ratio between the last three active days
  and the first three, converted to a per-day rate; favourites ratio
  and session length (staying power) scale how long that growth can
  be sustained, and short histories are discounted.
- The recent level is projected 30 days forward with a slowly decaying
  rate and compared with the visits still needed to reach 100,000.
- Platform drift is read from established games: in a viral week the
  listing bar drops and more picks are allowed; in a clearly shrinking
  week the program dares to return an empty list.

Pure Python 3 standard library, deterministic, no network.
Run it with `python3 main.py` (reads `/input`, writes `/output`), or
`python3 main.py <input-dir> <output-dir>` for local testing.
