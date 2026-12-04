# Roblox Breakout Radar

An offline program that reads a snapshot of Roblox games and ranks the
ones most likely to break out — the next game to pass 100,000 visits.

Built for make.fun's **Undervisited Radar: Rank the Next Roblox Breakout**
bounty ($500 in USDC).

## Run

```sh
python3 main.py < snapshot.json
```

Reads one JSON snapshot from stdin, writes game ids to stdout, best first,
one per line. Standard library only, no network, no randomness.

## Input

A JSON array of game records, or an object holding the array under
`games` / `snapshot` / `data` / `records` / `items`. Each record carries
the game's id, name, creator, total visits, favourites, average session
length, days since release, and the last two weeks of daily visits. Field
names are matched case- and underscore-insensitively, so `total_visits`,
`totalVisits` and `TotalVisits` all work.

## How it ranks

Only games under 25,000 total visits can be listed. Each candidate is
scored on:

- **Growth** — recent daily visits vs the early baseline (up to 20x).
- **Trend** — a sustained rising slope across the fortnight; flat or
  falling series score nothing here.
- **Consistency** — how many of the last 7 days sit clearly above the
  early baseline, so a single viral day does not count as growth.
- **Level** — absolute recent traction (saturates around 500 visits/day).
- **Favourites** — favourites per visit (saturates around 5%).
- **Session length** — longer sessions, on a log scale.
- **Spike penalty** — one day carrying the fortnight is a spike, not a
  breakout, and is heavily discounted.
- **Age** — young and climbing is the classic breakout; old and climbing
  is a revival and still counts, just a little less.

The shortlist is adaptive: only games scoring at least 4.0 are listed
(at most 50). A week with no breakout yields a short list or none,
instead of a confident-looking long one.

## Tests

`test_snapshot.json` is a synthetic snapshot with known archetypes. The
program ranks the genuine growers first (rocket, steady climber, viral
hit, revival, slow burn), drops the one-day spike, the flat games, the
fading game and the dead game below the threshold, and excludes the game
already over 25,000 visits.

Two stress checks on 200-game snapshots:

- **Dead week** (all flat or declining): 0 picks.
- **Viral week** (30 genuine growers among 200): all 30 picked, 0 flat
  games picked.

## License

MIT. See `LICENSE`.
