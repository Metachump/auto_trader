# Sleeves: smaller strategies that fit how each ticker moves

Training 2022-01-03 to 2024-12-31; locked test 2025-01-02 to 2026-10-23, run once and only for candidates that passed every training gate.

Look-ahead guard on the market ticker: dip_buy got through (30 days matched); breakout got through (30 days matched).

## Funnel

| After gate | Left |
|---|---|
| candidates | 44 |
| fits | 25 |
| profitable | 20 |
| trades | 18 |
| pf | 14 |
| neighbors | 11 |
| locked test | 7 |

## Passed every gate

- QQQ dip_buy
- QQQ breakout
- XLK dip_buy
- XLK breakout
- XLF breakout
- XLY dip_buy
- USO dip_buy

## Every candidate

| Ticker | Family | Has label | Stopped at | Train total | Train max DD | Trades | Profit factor | Worst neighbor | Test total | Test max DD (limit) |
|---|---|---|---|---|---|---|---|---|---|---|
| SPY | dip_buy | yes | pf | 0.7% | -11.1% | 26 | 1.05 | n/a | n/a | n/a (n/a) |
| SPY | breakout | no | fits | 21.5% | -10.0% | 8 | 3.85 | n/a | n/a | n/a (n/a) |
| QQQ | dip_buy | yes | passed all | 13.3% | -9.2% | 23 | 2.07 | 5.7% | 5.0% | -7.4% (-18.4%) |
| QQQ | breakout | yes | passed all | 33.2% | -10.2% | 7 | 5.44 | 13.5% | 14.4% | -11.1% (-20.3%) |
| IWM | dip_buy | yes | pf | 0.5% | -6.3% | 16 | 1.04 | n/a | n/a | n/a (n/a) |
| IWM | breakout | no | fits | -0.2% | -17.0% | 8 | 0.99 | n/a | n/a | n/a (n/a) |
| DIA | dip_buy | yes | neighbors | 9.5% | -7.0% | 29 | 1.66 | -2.3% | n/a | n/a (n/a) |
| DIA | breakout | no | fits | 0.8% | -12.5% | 9 | 1.06 | n/a | n/a | n/a (n/a) |
| XLK | dip_buy | yes | passed all | 11.3% | -9.5% | 20 | 1.89 | 4.2% | 11.5% | -10.2% (-19.0%) |
| XLK | breakout | yes | passed all | 24.4% | -11.4% | 9 | 5.00 | 6.5% | 20.2% | -15.6% (-22.8%) |
| XLF | dip_buy | no | fits | -9.2% | -14.8% | 22 | 0.59 | n/a | n/a | n/a (n/a) |
| XLF | breakout | yes | passed all | 6.9% | -15.6% | 9 | 1.33 | 5.6% | 5.1% | -4.8% (-31.2%) |
| XLE | dip_buy | yes | profitable | -10.0% | -23.3% | 30 | 0.81 | n/a | n/a | n/a (n/a) |
| XLE | breakout | no | fits | 22.5% | -22.9% | 9 | 1.87 | n/a | n/a | n/a (n/a) |
| XLV | dip_buy | yes | pf | 1.8% | -5.1% | 24 | 1.24 | n/a | n/a | n/a (n/a) |
| XLV | breakout | yes | neighbors | 4.5% | -10.4% | 9 | 1.46 | -1.0% | n/a | n/a (n/a) |
| XLI | dip_buy | yes | pf | 2.1% | -6.2% | 23 | 1.14 | n/a | n/a | n/a (n/a) |
| XLI | breakout | no | fits | -0.9% | -14.3% | 11 | 0.96 | n/a | n/a | n/a (n/a) |
| XLY | dip_buy | yes | passed all | 7.2% | -9.9% | 20 | 1.52 | 0.4% | 18.5% | -5.6% (-19.8%) |
| XLY | breakout | yes | locked test | 24.1% | -8.1% | 7 | 7.98 | 10.4% | -9.3% | -17.2% (-16.3%) |
| XLP | dip_buy | no | fits | -5.8% | -6.8% | 25 | 0.57 | n/a | n/a | n/a (n/a) |
| XLP | breakout | no | fits | 1.8% | -8.1% | 10 | 1.15 | n/a | n/a | n/a (n/a) |
| XLU | dip_buy | no | fits | -20.0% | -22.0% | 18 | 0.26 | n/a | n/a | n/a (n/a) |
| XLU | breakout | no | fits | -7.4% | -19.2% | 9 | 0.64 | n/a | n/a | n/a (n/a) |
| XLB | dip_buy | no | fits | -14.6% | -16.2% | 27 | 0.50 | n/a | n/a | n/a (n/a) |
| XLB | breakout | no | fits | -1.6% | -12.4% | 8 | 0.89 | n/a | n/a | n/a (n/a) |
| XLC | dip_buy | yes | locked test | 21.6% | -4.2% | 21 | 7.23 | 12.1% | -2.0% | -5.2% (-8.3%) |
| XLC | breakout | yes | locked test | 24.5% | -14.8% | 8 | 3.13 | 16.3% | -3.4% | -17.6% (-29.5%) |
| XLRE | dip_buy | no | fits | -5.5% | -8.0% | 13 | 0.61 | n/a | n/a | n/a (n/a) |
| XLRE | breakout | no | fits | 5.5% | -9.5% | 8 | 1.45 | n/a | n/a | n/a (n/a) |
| TLT | dip_buy | no | fits | -2.7% | -4.3% | 8 | 0.54 | n/a | n/a | n/a (n/a) |
| TLT | breakout | no | fits | -10.1% | -11.7% | 4 | 0.07 | n/a | n/a | n/a (n/a) |
| IEF | dip_buy | yes | trades | 0.2% | -2.6% | 14 | 1.06 | n/a | n/a | n/a (n/a) |
| IEF | breakout | yes | profitable | -3.8% | -8.7% | 8 | 0.51 | n/a | n/a | n/a (n/a) |
| SHY | dip_buy | yes | profitable | -0.6% | -0.8% | 13 | 0.39 | n/a | n/a | n/a (n/a) |
| SHY | breakout | yes | trades | 4.6% | -1.7% | 5 | 6.41 | n/a | n/a | n/a (n/a) |
| GLD | dip_buy | yes | locked test | 4.1% | -6.0% | 22 | 1.40 | 4.7% | 7.7% | -14.1% (-12.0%) |
| GLD | breakout | no | fits | 15.0% | -11.0% | 10 | 3.49 | n/a | n/a | n/a (n/a) |
| SLV | dip_buy | no | fits | -10.0% | -14.4% | 21 | 0.60 | n/a | n/a | n/a (n/a) |
| SLV | breakout | no | fits | -11.4% | -14.5% | 9 | 0.41 | n/a | n/a | n/a (n/a) |
| USO | dip_buy | yes | passed all | 19.1% | -13.1% | 17 | 2.55 | 5.4% | 4.5% | -16.2% (-26.2%) |
| USO | breakout | yes | profitable | -0.2% | -31.8% | 10 | 0.99 | n/a | n/a | n/a (n/a) |
| DBC | dip_buy | yes | profitable | -1.4% | -14.1% | 16 | 0.93 | n/a | n/a | n/a (n/a) |
| DBC | breakout | yes | neighbors | 13.0% | -16.6% | 8 | 1.96 | -26.7% | n/a | n/a (n/a) |
