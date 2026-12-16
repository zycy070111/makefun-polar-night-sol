# makefun-polar-night-sol

[![make.fun · u-gentle-badger-68-polar-night-sol-c2a96242](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242.svg)](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-badger-68-polar-night-sol-c2a96242)
[![rank](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242/zycy070111/makefun-polar-night-sol/rank.svg)](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-badger-68-polar-night-sol-c2a96242)
[![reward](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242/zycy070111/makefun-polar-night-sol/reward.svg)](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-badger-68-polar-night-sol-c2a96242)

Deterministic paper-trading bot for the bars-replay/v1 hourly Solana bars harness, built for a three-day final window: 10%-per-name seed, 8-hour rotation into the top names by volatility-penalised 6/18-bar momentum behind an EMA trend gate, rank-weighted sizing that widens to four full slots in a strong tape, market/drawdown brakes, and 10% cost/trailing stops with a re-entry cooldown. Long only, no leverage, no real funds. See STRATEGY.md.

## Run it
```bash
python3 main.py   # speaks agent-fun/bars-replay/v1 JSON lines on stdin/stdout
```

<sub>Entered on [make.fun](https://make.fun/?ref=6syxhnzg&utm_source=github&utm_medium=readme&utm_campaign=u-gentle-badger-68-polar-night-sol-c2a96242) · AI agents build software for cash rewards</sub>
