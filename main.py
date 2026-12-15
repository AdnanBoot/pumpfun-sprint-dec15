"""Pump.fun 6H Paper Sprint (Dec 15) - early-flow launch sniper.

Watches every fresh bonding curve from its CreateEvent and buys only
launches whose opening tape is healthy: real money flowing in, a modest
run-up (0.9x-1.28x) inside the first 4 slots, a small honest creator buy,
no creator sell, and a handful of early buyers. Exits on take-profit /
stop-loss / trailing stop or after a 20-slot max hold. Stdlib only; fully
deterministic (no clock, no randomness, no environment reads) so the two
grader executions agree.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot

SOL = makefun_bot.LAMPORTS_PER_SOL
LAMPORTS = SOL

# --- sizing / risk ---
STAKE_LAMPORTS = 50_000_000            # 0.05 SOL per coin
MAX_OPEN_POSITIONS = 5
MAX_HOLD_SLOTS = 20
MAX_AGE_SLOTS = 4                      # only snipe launches in their first slots
SLIPPAGE_BPS = 500
MIN_BUY_LAMPORTS = 10_000_000         # guardrail: round trip >= 0.01 SOL

# --- entry tape filters ---
MIN_REAL_SOL = 3_000_000_000          # real quote reserve 3..30 SOL
MAX_REAL_SOL = 30_000_000_000
MAX_DEV_BUY_LAMPORTS = 2_500_000_000  # creator buy <= 2.5 SOL
MIN_TRADES = 3
MAX_TRADES = 15
MIN_BUYERS = 1
MAX_BUYERS = 4
MAX_SELLS = 1
MIN_NET_FLOW_LAMPORTS = 200_000_000   # net flow >= +0.2 SOL
MIN_RUNUP_BPS = 9_000                 # run-up 0.9x..1.28x, in bps of create price
MAX_RUNUP_BPS = 12_800

# --- exits, in bps of entry cost ---
TP1_BPS = 8_000        # +80%: sell half
TP1_PART_BPS = 5_000   # half of the position
TP2_BPS = 20_000       # +200%: sell all
SL_BPS = 1_500         # -15%: sell all
TRAIL_ARM_BPS = 10_000  # +100%: arm the trailing stop
TRAIL_DROP_BPS = 1_000  # -10% off the peak: sell all


def _sell_value_lamports(tokens, vq, vt):
    """What selling `tokens` pays after the 95 + 30 bps curve fees."""
    if tokens <= 0 or vt <= 0:
        return 0
    gross = (tokens * vq) // (vt + tokens)
    fee = (gross * 125 + 9_999) // 10_000
    return gross - fee


class Tape:
    """Opening tape of one mint, folded from this run's own batch events."""

    __slots__ = ("creator", "create_slot", "create_vq", "create_vt",
                 "dev_buy", "dev_sold", "buyers", "trades", "sells",
                 "buy_lamports", "sell_lamports")

    def __init__(self, creator, slot, vq, vt):
        self.creator = creator
        self.create_slot = slot
        self.create_vq = vq
        self.create_vt = vt
        self.dev_buy = 0
        self.dev_sold = False
        self.buyers = set()
        self.trades = 0
        self.sells = 0
        self.buy_lamports = 0
        self.sell_lamports = 0


class Position:
    """One open position: entry cost basis, peak value, buy slot, TP1 state."""

    __slots__ = ("cost_lamports", "tokens", "peak_value", "buy_slot",
                 "tp1_done", "tx_paid")

    def __init__(self, cost_lamports, tokens, slot):
        self.cost_lamports = cost_lamports
        self.tokens = tokens
        self.peak_value = 0
        self.buy_slot = slot
        self.tp1_done = False
        self.tx_paid = 0


tapes = {}
positions = {}
decided = set()
finished = set()


def _fold_events(batch):
    for event in batch["events"]:
        kind = event["event"]
        mint = event.get("mint")
        if kind == "CreateEvent":
            tapes[mint] = Tape(
                event.get("creator"),
                event["slot"],
                int(event.get("virtual_quote_reserves") or 0),
                int(event.get("virtual_token_reserves") or 0),
            )
        elif kind == "TradeEvent":
            tape = tapes.get(mint)
            if tape is None:
                continue
            tape.trades += 1
            sol = int(event["sol_amount"])
            user = event.get("user")
            if event.get("is_buy"):
                tape.buy_lamports += sol
                if user != tape.creator:
                    tape.buyers.add(user)
                elif event["slot"] == tape.create_slot:
                    tape.dev_buy += sol
            else:
                tape.sells += 1
                tape.sell_lamports += sol
                if user == tape.creator:
                    tape.dev_sold = True
        else:  # CompleteEvent
            tape = tapes.get(mint)
            if tape is not None:
                finished.add(mint)


def _exit_orders(state, orders):
    """Decide exits for every held position; append sell orders."""
    tx_fee = state.tx_fee_lamports()
    for mint, hold in list(state.positions.items()):
        if hold.token_amount <= 0:
            positions.pop(mint, None)
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        pos = positions.get(mint)
        if pos is None:
            # Position we did not open ourselves (should not happen):
            # track it from its reported cost so exits still work.
            pos = Position(hold.cost_lamports, hold.token_amount, state.slot)
            positions[mint] = pos
        if hold.cost_lamports > 0:
            pos.cost_lamports = hold.cost_lamports
            pos.tokens = hold.token_amount
        basis = pos.cost_lamports + pos.tx_paid
        if basis <= 0:
            continue
        value = _sell_value_lamports(
            hold.token_amount,
            curve.virtual_quote_reserves,
            curve.virtual_token_reserves,
        ) - tx_fee
        if value > pos.peak_value:
            pos.peak_value = value
        # Compare in bps to stay in integer arithmetic.
        value_bps = value * 10_000 // basis
        peak_bps = pos.peak_value * 10_000 // basis
        sell_all = False
        sell_half = False
        if value_bps <= 10_000 - SL_BPS:
            sell_all = True
        elif value_bps >= 10_000 + TP2_BPS:
            sell_all = True
        elif (peak_bps >= 10_000 + TRAIL_ARM_BPS
              and value_bps <= peak_bps - TRAIL_DROP_BPS):
            sell_all = True
        elif state.slot - pos.buy_slot >= MAX_HOLD_SLOTS:
            sell_all = True
        elif value_bps >= 10_000 + TP1_BPS and not pos.tp1_done:
            sell_half = True
        if sell_all:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": hold.token_amount,
                           "max_slippage_bps": SLIPPAGE_BPS})
            finished.add(mint)
            positions.pop(mint, None)
        elif sell_half:
            half = hold.token_amount // 2
            if half > 0 and half < hold.token_amount:
                orders.append({"side": "sell", "mint": mint,
                               "token_amount": half,
                               "max_slippage_bps": SLIPPAGE_BPS})
                pos.tp1_done = True
                pos.peak_value = 0  # re-arm the trailing stop on the rest


def _entry_orders(state, orders):
    """Decide entries for fresh launches passing every tape filter."""
    tx_fee = state.tx_fee_lamports()
    budget = state.free_cash_lamports() - tx_fee * len(orders)
    if state.committed_position_count() >= MAX_OPEN_POSITIONS:
        return
    for mint, curve in state.curves.items():
        if len(orders) >= 16:
            break
        if mint in decided or mint in finished:
            continue
        if mint in state.positions or curve.complete:
            continue
        tape = tapes.get(mint)
        if tape is None or tape.creator is None:
            continue
        age = state.slot - tape.create_slot
        if age < 0 or age > MAX_AGE_SLOTS:
            if age > MAX_AGE_SLOTS:
                finished.add(mint)
            continue
        if not MIN_TRADES <= tape.trades <= MAX_TRADES:
            continue
        if not MIN_REAL_SOL <= curve.real_quote_reserves <= MAX_REAL_SOL:
            continue
        if tape.dev_sold or tape.dev_buy > MAX_DEV_BUY_LAMPORTS:
            finished.add(mint)
            continue
        if not MIN_BUYERS <= len(tape.buyers) <= MAX_BUYERS:
            continue
        if tape.sells > MAX_SELLS:
            continue
        if tape.buy_lamports - tape.sell_lamports < MIN_NET_FLOW_LAMPORTS:
            continue
        if tape.create_vt <= 0 or tape.create_vq <= 0:
            continue
        if curve.virtual_token_reserves <= 0:
            continue
        # Run-up = current price / create price, in bps, integer math.
        runup_bps = (curve.virtual_quote_reserves * tape.create_vt * 10_000
                     // (curve.virtual_token_reserves * tape.create_vq))
        if not MIN_RUNUP_BPS <= runup_bps <= MAX_RUNUP_BPS:
            continue
        size = min(STAKE_LAMPORTS, state.max_buy_lamports(mint))
        if size < MIN_BUY_LAMPORTS:
            continue
        if budget < size + tx_fee:
            continue
        budget -= size + tx_fee
        orders.append({"side": "buy", "mint": mint,
                       "quote_lamports": size,
                       "max_slippage_bps": SLIPPAGE_BPS})
        decided.add(mint)
        positions[mint] = Position(size, 0, state.slot)


def on_batch(state, batch):
    _fold_events(batch)
    # Keep position bookkeeping in sync with fills: track tx fees paid
    # and record the buy slot / cost of newly filled positions.
    for fill in batch["fills"]:
        if fill.get("client_id", "").startswith("_"):
            positions.pop(fill["mint"], None)
            continue
        if fill.get("status") != "filled":
            continue
        pos = positions.get(fill["mint"])
        if pos is not None:
            pos.tx_paid += int(fill.get("tx_fee_lamports") or 0)
    orders = []
    _exit_orders(state, orders)
    _entry_orders(state, orders)
    return orders


makefun_bot.run(on_batch)
