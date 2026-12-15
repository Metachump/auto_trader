# Asset study: how each asset moves

Training window only: 2022-01-03 to 2024-12-31. No bar after 2024-12-31 was read. No trading strategies.

Definitions: "its line" is the 200-bar average close; uptrend/downtrend is set by the previous close being above/below it. Keeps going: 50-bar-high closes above the line, 20-bar return minus the average 20-bar return, needs at least 6 events. Snaps back: RSI(2) below 10 above the line, 5-bar return minus the average 5-bar return, needs at least 12 events. Holds up: annualized return on SPY downtrend days beats BIL's and correlation with SPY below 0.5. Calm/wild days: the market ticker's trailing 20-bar volatility at or below / above its median in the window. BTC-USD is measured on its own bars (weekends included) and lined up on SPY's days for correlation, downtrend-day returns and calm/wild moves. Engine and safe candidates that aren't study tickers (the single stocks) are profiled too. SMR's history starts 2022-03-01, so it has fewer bars and no line until late 2022.

## Keeps going (13)

- QQQ: keeps going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, rough ride.
- XLK: keeps going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, rough ride.
- XLF: keeps going after new highs, doesn't bounce after quick drops, moves closely with the market, doesn't hold up when the market falls, rough ride.
- XLV: keeps going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, middling ride.
- XLY: keeps going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, rough ride.
- XLC: keeps going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, rough ride.
- IEF: keeps going after new highs, bounces after quick drops, barely moves with the market, doesn't hold up when the market falls, middling ride.
- SHY: keeps going after new highs, bounces after quick drops, barely moves with the market, doesn't hold up when the market falls, smooth ride.
- BIL: keeps going after new highs, too few quick drops to judge (1), barely moves with the market, doesn't hold up when the market falls, smooth ride.
- USO: keeps going after new highs, bounces after quick drops, barely moves with the market, doesn't hold up when the market falls, rough ride.
- DBC: keeps going after new highs, bounces after quick drops, barely moves with the market, holds up when the market falls, rough ride.
- BTC-USD: keeps going after new highs, bounces after quick drops, partly moves with the market, doesn't hold up when the market falls, rough ride.
- IOVA: keeps going after new highs, too few quick drops to judge (10), barely moves with the market, doesn't hold up when the market falls, rough ride.

## Snaps back (17)

- SPY: doesn't keep going after new highs, bounces after quick drops, is the market, doesn't hold up when the market falls, middling ride.
- QQQ: keeps going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, rough ride.
- IWM: doesn't keep going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, rough ride.
- DIA: doesn't keep going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, middling ride.
- XLK: keeps going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, rough ride.
- XLE: doesn't keep going after new highs, bounces after quick drops, partly moves with the market, holds up when the market falls, rough ride.
- XLV: keeps going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, middling ride.
- XLI: doesn't keep going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, middling ride.
- XLY: keeps going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, rough ride.
- XLC: keeps going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, rough ride.
- IEF: keeps going after new highs, bounces after quick drops, barely moves with the market, doesn't hold up when the market falls, middling ride.
- SHY: keeps going after new highs, bounces after quick drops, barely moves with the market, doesn't hold up when the market falls, smooth ride.
- GLD: doesn't keep going after new highs, bounces after quick drops, barely moves with the market, doesn't hold up when the market falls, middling ride.
- USO: keeps going after new highs, bounces after quick drops, barely moves with the market, doesn't hold up when the market falls, rough ride.
- DBC: keeps going after new highs, bounces after quick drops, barely moves with the market, holds up when the market falls, rough ride.
- BTC-USD: keeps going after new highs, bounces after quick drops, partly moves with the market, doesn't hold up when the market falls, rough ride.
- LRCX: doesn't keep going after new highs, bounces after quick drops, moves closely with the market, doesn't hold up when the market falls, rough ride.

## Holds up (4)

- XLE: doesn't keep going after new highs, bounces after quick drops, partly moves with the market, holds up when the market falls, rough ride.
- XLU: doesn't keep going after new highs, doesn't bounce after quick drops, partly moves with the market, holds up when the market falls, rough ride.
- DBC: keeps going after new highs, bounces after quick drops, barely moves with the market, holds up when the market falls, rough ride.
- UNH: doesn't keep going after new highs, doesn't bounce after quick drops, partly moves with the market, holds up when the market falls, rough ride.

## No label (9)

- XLP: doesn't keep going after new highs, doesn't bounce after quick drops, partly moves with the market, doesn't hold up when the market falls, middling ride.
- XLB: doesn't keep going after new highs, doesn't bounce after quick drops, moves closely with the market, doesn't hold up when the market falls, middling ride.
- XLRE: doesn't keep going after new highs, doesn't bounce after quick drops, partly moves with the market, doesn't hold up when the market falls, rough ride.
- TLT: too few new highs to judge (5), too few quick drops to judge (9), barely moves with the market, doesn't hold up when the market falls, rough ride.
- SLV: doesn't keep going after new highs, doesn't bounce after quick drops, barely moves with the market, doesn't hold up when the market falls, rough ride.
- ORCL: doesn't keep going after new highs, doesn't bounce after quick drops, partly moves with the market, doesn't hold up when the market falls, rough ride.
- PFE: too few new highs to judge (5), doesn't bounce after quick drops, partly moves with the market, doesn't hold up when the market falls, rough ride.
- SMR: too few new highs to judge (4), too few quick drops to judge (6), barely moves with the market, doesn't hold up when the market falls, rough ride.
- UAL: doesn't keep going after new highs, doesn't bounce after quick drops, partly moves with the market, doesn't hold up when the market falls, rough ride.

## Key numbers

| Ticker | Type | Return/yr | Vol | Max DD | Uptrend | Trend gap | Keeps edge (n) | Snaps edge (n) | Snaps below line (n) | Corr | Market-down return | Calm / wild move |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SPY | Stock indices | 8.7% | 17.5% | -24.5% | 71% | 4.0% | -1.65% (20) | 0.69% (25) | 0.61% (18) | 1.00 | 5.9% | 0.58% / 1.05% |
| QQQ | Stock indices | 9.1% | 23.7% | -34.8% | 66% | 28.0% | 0.23% (16) | 0.66% (23) | -0.83% (17) | 0.95 | -0.2% | 0.82% / 1.43% |
| IWM | Stock indices | 0.7% | 23.2% | -26.9% | 53% | 6.3% | -0.51% (10) | 0.11% (17) | -0.53% (22) | 0.85 | 9.3% | 0.97% / 1.32% |
| DIA | Stock indices | 7.2% | 14.7% | -20.8% | 75% | -9.0% | -0.47% (16) | 0.32% (31) | -0.97% (14) | 0.92 | 12.1% | 0.52% / 0.85% |
| XLK | Sectors | 10.8% | 25.3% | -33.1% | 70% | 8.5% | 0.15% (14) | 0.37% (21) | 0.53% (19) | 0.93 | 9.4% | 0.94% / 1.49% |
| XLF | Sectors | 8.9% | 18.8% | -25.8% | 63% | 0.7% | 0.34% (15) | -0.84% (23) | -0.11% (23) | 0.82 | 4.7% | 0.68% / 1.08% |
| XLE | Sectors | 18.8% | 26.3% | -26.0% | 83% | -74.0% | -0.65% (15) | 0.29% (30) | 0.53% (16) | 0.40 | 33.2% | 0.91% / 1.58% |
| XLV | Sectors | 1.2% | 14.3% | -16.1% | 68% | -34.6% | 0.11% (14) | 0.01% (25) | 0.30% (25) | 0.73 | 10.5% | 0.54% / 0.84% |
| XLI | Sectors | 9.7% | 17.1% | -21.6% | 73% | -3.6% | -0.77% (17) | 0.08% (26) | 0.15% (18) | 0.87 | 15.3% | 0.67% / 0.99% |
| XLY | Sectors | 3.1% | 25.3% | -39.4% | 60% | 0.8% | 3.29% (10) | 0.46% (21) | -0.17% (23) | 0.89 | -9.1% | 0.90% / 1.51% |
| XLP | Sectors | 3.4% | 13.3% | -16.3% | 74% | -42.7% | -0.64% (15) | -0.04% (25) | -0.02% (17) | 0.62 | -1.5% | 0.52% / 0.74% |
| XLU | Sectors | 5.5% | 18.3% | -25.3% | 60% | -19.1% | -1.30% (14) | -1.14% (21) | -0.72% (22) | 0.48 | 10.6% | 0.80% / 0.96% |
| XLB | Sectors | 0.0% | 19.2% | -24.7% | 70% | -24.4% | -0.06% (12) | -0.16% (28) | -0.39% (22) | 0.81 | 8.8% | 0.71% / 1.14% |
| XLC | Sectors | 8.5% | 23.0% | -41.5% | 64% | 59.9% | 0.97% (16) | 1.28% (20) | -0.67% (17) | 0.85 | -8.3% | 0.79% / 1.34% |
| XLRE | Sectors | -4.2% | 21.0% | -33.5% | 50% | -9.4% | -0.24% (10) | -0.40% (17) | -0.49% (30) | 0.69 | -4.7% | 0.84% / 1.14% |
| TLT | Bonds | -12.7% | 17.8% | -39.8% | 28% | -32.7% | 0.71% (5) | -0.16% (9) | 0.02% (43) | 0.09 | -23.0% | 0.82% / 0.99% |
| IEF | Bonds | -4.1% | 8.9% | -18.8% | 44% | -4.8% | 0.03% (8) | 0.04% (15) | 0.02% (36) | 0.13 | -6.6% | 0.39% / 0.50% |
| SHY | Bonds | 1.4% | 2.3% | -4.9% | 63% | 6.9% | 0.26% (13) | 0.11% (14) | -0.03% (22) | 0.13 | -1.1% | 0.09% / 0.12% |
| BIL | Cash | 3.9% | 0.3% | -0.0% | 91% | 3.8% | 0.02% (34) | -0.08% (1) | -0.07% (4) | 0.02 | 1.9% | 0.02% / 0.01% |
| GLD | Metals | 12.9% | 14.6% | -21.0% | 77% | -7.8% | -0.34% (16) | 0.02% (26) | -0.34% (16) | 0.16 | -2.4% | 0.67% / 0.74% |
| SLV | Metals | 7.6% | 28.7% | -33.0% | 60% | -20.0% | -0.95% (12) | -1.02% (23) | 0.54% (28) | 0.27 | -3.5% | 1.31% / 1.40% |
| USO | Commodities | 11.3% | 34.1% | -36.2% | 57% | -46.3% | 0.18% (12) | 0.55% (17) | 0.80% (28) | 0.11 | -0.9% | 1.36% / 1.94% |
| DBC | Commodities | 4.5% | 19.5% | -27.3% | 49% | -21.8% | 1.23% (10) | 0.85% (16) | 0.34% (34) | 0.18 | 4.5% | 0.70% / 1.12% |
| BTC-USD | Crypto | 26.3% | 54.4% | -66.7% | 54% | 155.3% | 4.13% (16) | 1.17% (31) | -0.82% (36) | 0.42 | -29.0% | 2.27% / 2.63% |
| IOVA | Single stocks | -27.2% | 88.4% | -82.7% | 26% | -44.3% | 3.48% (6) | -6.68% (10) | 0.25% (43) | 0.30 | -67.9% | 3.65% / 3.99% |
| LRCX | Single stocks | 1.1% | 45.1% | -56.4% | 55% | 26.9% | -2.67% (12) | 1.57% (15) | -1.68% (23) | 0.71 | 24.3% | 1.79% / 2.45% |
| ORCL | Single stocks | 25.7% | 31.0% | -31.0% | 70% | 33.3% | -1.42% (15) | -0.13% (24) | -1.32% (16) | 0.57 | 40.9% | 1.28% / 1.36% |
| PFE | Single stocks | -18.8% | 24.4% | -51.2% | 34% | -28.7% | -3.00% (5) | -0.94% (20) | -0.14% (41) | 0.32 | -1.5% | 1.12% / 1.22% |
| SMR | Single stocks | 22.6% | 95.4% | -87.5% | 28% | 257.9% | 23.27% (4) | 4.83% (6) | 0.17% (24) | 0.23 | -8.3% | 4.94% / 2.91% |
| UAL | Single stocks | 28.9% | 45.7% | -41.2% | 52% | -19.4% | -0.75% (14) | -1.86% (16) | 0.17% (28) | 0.53 | -0.7% | 1.76% / 2.39% |
| UNH | Single stocks | 1.7% | 24.4% | -22.1% | 66% | -28.0% | -1.65% (14) | -0.84% (24) | 0.92% (23) | 0.31 | 11.2% | 1.09% / 1.09% |
