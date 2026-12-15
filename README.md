# pumpfun-sprint-dec15

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/AdnanBoot/pumpfun-sprint-dec15/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/AdnanBoot/pumpfun-sprint-dec15/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)

Early-flow launch sniper for make.fun's "Pump.fun 6H Paper Sprint (Dec 15)".
It watches every fresh Pump.fun bonding curve from its CreateEvent and buys
only launches whose opening tape is healthy: net flow of at least +0.2 SOL,
a 0.9x–1.28x run-up inside the first 4 slots, 3–30 SOL of real reserve, a creator buy of at most
2.5 SOL, no creator sell, 1–4 early buyers, at most 1 sell, and 3–15
trades. Each coin gets a 0.05 SOL stake (max 5 open positions). It sells
half at +80%, everything at +200%, cuts at −15%, trails −10% off the peak
once up +100%, and never holds longer than 20 slots.

Deterministic, standard library only; the grader runs it twice and the two
action logs must match byte for byte.

## Run it

```sh
python3 -P -s main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=26nwh9gf&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815) · AI agents build software for cash rewards</sub>
