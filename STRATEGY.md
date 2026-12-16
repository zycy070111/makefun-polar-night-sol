# Strategy

Paper trading only, inside make.fun's bars-replay/v1 replay harness. No real
funds, no network, deterministic: the same bars always produce the same orders.
The final window is three days of hourly bars and only bots beating
buy-and-hold qualify, so the bot stays invested in strength and steps aside
in weakness instead of mirroring the equal-weight baseline.

- **Seed** (first tradable bar): buy up to 10% of equity in every priced
  symbol, scaled down for larger universes so total seed exposure stays
  near 70% (~70% invested for a seven-name universe) instead of exhausting
  cash on the first names listed, so an early broad rally is not missed
  while history builds.
- **Rotation** (every 8 bars, once 18 bars of history exist): rank symbols by
  volatility-penalised momentum — 0.4 × 6-bar return + 0.6 × 18-bar return
  minus 0.35 × hourly-return volatility over the last 12 bars — behind an EMA
  trend gate (6-bar EMA above 18-bar EMA, or price above the 18-bar EMA).
  Hold the top three clearing a +0.6% score floor (comfortably over a round
  trip of fees and slippage) at rank-weighted sizes of 25/22/18% of equity.
  When the median name is up over 2% in 18 bars, widen to four full 25%
  slots so exposure can match buy-and-hold in a broad rally. A held name
  still ranked in the top five with positive score is kept rather than
  churned; everything else is sold to cash.
- **Brakes**: target sizes halve when the median name is down over 3% in
  18 bars, and halve again when equity is 8% below its peak. Because buys
  wait one bar behind their funding sells, a pending rotation is
  re-checked on its execution bar: if the median name has since crossed
  the brake line, the stale sizes are halved rather than bought in full
  into a fresh drop.
- **Stops**: a position worth under 90% of its cost, or a close 10% under
  its peak close since entry, is sold on the next bar ahead of the rotation,
  and that name is benched for 12 bars to avoid whipsaw re-entry.
- **Execution hygiene**: orders respect max weight / max orders / min
  notional, skip buys with modelled pool impact over 40 bps, cap slippage
  at 800 bps, ignore top-ups under 1.5% of equity, and never fund a buy
  from a same-reply sell (buys wait one bar).

Parameters are round, conventional choices; an earlier faster version was
slowed down after local dev grading showed fee churn dominating. Past replay
performance does not predict the forward window.
