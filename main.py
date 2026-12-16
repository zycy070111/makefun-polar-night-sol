"""Polar-night hourly SOL-universe bot for bars-replay/v1 (paper only).

The final window is only three days of hourly bars, so this bot is built
for a short horizon rather than a slow rotation:

- Seed mostly invested (up to 10% in each priced symbol, scaled so
  total seed exposure stays near 70% whatever the universe size) so
  an early broad rally is not missed while history builds;
  buy-and-hold is the bar to beat, and sitting in cash through an
  uptrend cannot beat it.
- Every 8 bars, once 18 bars of history exist, rank names by a
  volatility-penalised blend of 6-bar and 18-bar momentum, gated by a
  short EMA trend check (fast EMA above slow EMA, or price above the
  slow EMA). Only names clearing a fee-aware momentum floor are held,
  concentrated in the top three at rank-weighted sizes (25/22/18%),
  widening to four full 25% slots when the median name is up over 2%
  in 18 bars, so winners carry more weight than in the equal-weight
  baseline and exposure can match it in a broad rally,
  while losers are dropped to cash. A held name still in the top
  five with positive score is kept rather than churned.
- Brakes: if the median name is down sharply over 18 bars, or equity
  has fallen 8% from its peak, target sizes are halved. A position
  down 10% from cost, or 10% from its peak close since entry, is
  sold immediately and that name is benched for 12 bars to avoid whipsaw
  re-entry.
- Execution respects the harness caps and min notional, skips buys
  with large modelled pool impact, avoids dust top-ups, and never
  funds a buy from a same-reply sell (buys wait one bar).

Deterministic, long only, no leverage, no network, no real funds.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SEED_WEIGHT_BPS = 1000
RANK_WEIGHTS_BPS = (2500, 2200, 1800)
REBALANCE_EVERY = 8
MIN_HISTORY = 19          # closes needed before the first rotation
MOMENTUM_FLOOR = 0.006    # +0.6%: comfortably over a round trip of fees+slippage
VOL_PENALTY = 0.35
STOP_LOSS = 0.90          # sell under 90% of cost
TRAILING_STOP = 0.90      # sell 10% under the peak close since entry
COOLDOWN_BARS = 12
MARKET_BRAKE_RET = -0.03  # median 18-bar return that halves sizes
STRONG_MARKET_RET = 0.02  # median 18-bar return that widens to four full slots
STRONG_WEIGHTS_BPS = (2500, 2500, 2500, 2500)
DRAWDOWN_BRAKE = 0.92     # equity vs peak that halves sizes
MIN_TOPUP_BPS = 150       # ignore top-ups under 1.5% of equity
MAX_SLIPPAGE_BPS = 800
MAX_IMPACT_BPS = 40

closes = {}          # symbol -> [close float, ...] in batch order
peak_close = {}      # held symbol -> highest close seen since entry
benched_until = {}   # symbol -> first seq it may be bought again
pending = None       # (symbols, brake_factor) to buy on the next bar
seeded = False
next_rebalance = None
peak_equity = 0
orders_sent = 0


def ema(values, span):
    alpha = 2.0 / (span + 1.0)
    out = values[0]
    for v in values[1:]:
        out += alpha * (v - out)
    return out


def score(symbol):
    """Volatility-penalised momentum with an EMA trend gate, or None."""
    hist = [c for c in closes.get(symbol, []) if c > 0]
    if len(hist) < MIN_HISTORY:
        return None
    ret6 = hist[-1] / hist[-7] - 1.0
    ret18 = hist[-1] / hist[-19] - 1.0
    mom = 0.4 * ret6 + 0.6 * ret18
    rets = [hist[i] / hist[i - 1] - 1.0 for i in range(len(hist) - 12, len(hist))]
    mean = sum(rets) / len(rets)
    vol = math.sqrt(sum((r - mean) ** 2 for r in rets) / len(rets))
    fast = ema(hist, 6)
    slow = ema(hist, 18)
    if not (fast > slow or hist[-1] > slow):
        return None
    return mom - VOL_PENALTY * vol


def median_ret18(state):
    rets = []
    for entry in state.hello["symbols"]:
        hist = [c for c in closes.get(entry["symbol"], []) if c > 0]
        if len(hist) >= 19:
            rets.append(hist[-1] / hist[-19] - 1.0)
    if not rets:
        return 0.0
    rets.sort()
    return rets[len(rets) // 2]


def buy_orders(state, ranked, brake, weights=RANK_WEIGHTS_BPS):
    """ranked: symbols best-first. Size each toward its rank weight."""
    caps = state.hello["caps"]
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    min_topup = state.equity * MIN_TOPUP_BPS // 10000
    orders = []
    cash = state.cash
    for rank, symbol in enumerate(ranked):
        if state.close(symbol) is None:
            continue
        weight = weights[min(rank, len(weights) - 1)]
        weight = min(int(weight * brake), caps["max_weight_bps"])
        target = state.equity * weight // 10000
        held = state.positions.get(symbol)
        current = state.value(symbol, held.qty) if held else 0
        amount = min(target - current, state.weight_room(symbol), cash)
        if amount < min_notional or amount <= 0:
            continue
        if held and amount < min_topup:
            continue
        impact = state.impact_bps(symbol, amount)
        if impact is not None and impact > MAX_IMPACT_BPS:
            continue
        orders.append({
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": amount,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        })
        cash -= amount
    return orders


def seed_orders(state, symbols):
    caps = state.hello["caps"]
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    # Scale the per-name seed so total seed exposure stays near 70%
    # whatever the universe size: a flat 10% each would leave a small
    # universe under-invested and, in a large one, exhaust cash on the
    # first names listed, biasing the seed toward list order.
    seed_bps = min(SEED_WEIGHT_BPS, 7000 // max(len(symbols), 1))
    target = state.equity * min(seed_bps, caps["max_weight_bps"]) // 10000
    orders = []
    cash = state.cash
    for symbol in symbols:
        amount = min(target, state.weight_room(symbol), cash)
        if amount < min_notional or amount <= 0:
            continue
        impact = state.impact_bps(symbol, amount)
        if impact is not None and impact > MAX_IMPACT_BPS:
            continue
        orders.append({
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": amount,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        })
        cash -= amount
    return orders


def sell_order(symbol, qty):
    return {
        "side": "sell",
        "symbol": symbol,
        "qty": qty,
        "max_slippage_bps": MAX_SLIPPAGE_BPS,
    }


def on_batch(state, batch):
    global pending, seeded, next_rebalance, peak_equity, orders_sent
    for entry in state.hello["symbols"]:
        symbol = entry["symbol"]
        close = state.close(symbol)
        closes.setdefault(symbol, []).append(float(close) if close else 0.0)
        if symbol in state.positions and close:
            peak_close[symbol] = max(peak_close.get(symbol, 0.0), float(close))
    for symbol in list(peak_close):
        if symbol not in state.positions:
            del peak_close[symbol]
    peak_equity = max(peak_equity, state.equity)
    if state.warming_up:
        return []
    max_orders = state.hello["caps"]["max_orders_per_bar"]

    def emit(orders):
        global orders_sent
        orders = orders[:max_orders]
        orders_sent += len(orders)
        return orders

    if not seeded:
        priced = [e["symbol"] for e in state.hello["symbols"]
                  if state.close(e["symbol"]) is not None]
        if not priced:
            return []
        seeded = True
        next_rebalance = state.seq + MIN_HISTORY
        return emit(seed_orders(state, priced))

    if pending is not None:
        ranked, brake, weights = pending
        pending = None
        ranked = [s for s in ranked if state.seq >= benched_until.get(s, 0)]
        # The buy decision is one bar stale by construction (sells had
        # to settle first). If the tape has since turned down past the
        # market-brake line, halve the stale sizes rather than buying
        # the full rotation into a fresh drop; the next rotation can
        # top up if the weakness proves transient.
        if brake >= 1.0 and median_ret18(state) < MARKET_BRAKE_RET:
            brake *= 0.5
        return emit(buy_orders(state, ranked, brake, weights))

    # Stops run every bar, ahead of the rotation.
    stops = []
    for symbol, holding in list(state.positions.items()):
        close = state.close(symbol)
        value = state.value(symbol, holding.qty)
        hit_cost = holding.cost > 0 and value < STOP_LOSS * holding.cost
        peak = peak_close.get(symbol, 0.0)
        hit_trail = bool(close and peak and float(close) < TRAILING_STOP * peak)
        if hit_cost or hit_trail:
            stops.append(sell_order(symbol, holding.qty))
            benched_until[symbol] = state.seq + COOLDOWN_BARS
    if stops:
        return emit(stops)

    if next_rebalance is None or state.seq < next_rebalance:
        return []
    next_rebalance = state.seq + REBALANCE_EVERY

    scored = []
    for entry in state.hello["symbols"]:
        symbol = entry["symbol"]
        if state.seq < benched_until.get(symbol, 0):
            continue
        value = score(symbol)
        if value is not None and value > MOMENTUM_FLOOR:
            scored.append((value, symbol))
    scored.sort(key=lambda item: (-item[0], item[1]))
    # In a broadly strong tape, widen to four full-weight slots so the
    # book's exposure can match buy-and-hold's; concentration alone
    # cannot beat a fully invested baseline in a rally.
    strong = median_ret18(state) > STRONG_MARKET_RET
    weights = STRONG_WEIGHTS_BPS if strong else RANK_WEIGHTS_BPS
    want = [symbol for _, symbol in scored[:len(weights)]]
    # Hysteresis: a held name still ranked in the top five with positive
    # score is kept (not topped up) instead of being sold and possibly
    # rebought a rotation later; churn fees are the main drag here.
    keep = set(want)
    for value, symbol in scored[len(weights):5]:
        if symbol in state.positions and value > 0:
            keep.add(symbol)

    brake = 1.0
    if median_ret18(state) < MARKET_BRAKE_RET:
        brake *= 0.5
    if peak_equity and state.equity < DRAWDOWN_BRAKE * peak_equity:
        brake *= 0.5

    sells = [sell_order(symbol, holding.qty)
             for symbol, holding in list(state.positions.items())
             if symbol not in keep]
    if sells:
        pending = (want, brake, weights)
        return emit(sells)
    return emit(buy_orders(state, want, brake, weights))


makefun_bars.run(on_batch)
