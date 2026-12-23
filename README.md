# QarorLab 🇺🇿

**An open-source financial decision engine and macro monitor for Uzbekistan households, small business owners, and economics researchers.**

[![Live App](https://img.shields.io/badge/Live%20App-qarorlab.streamlit.app-brightgreen)](https://qarorlab.streamlit.app)
[![Python](https://img.shields.io/badge/Python-3.11+-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Daily Ingest](https://github.com/aqanovo/qarorlab/actions/workflows/daily_ingest.yml/badge.svg)](https://github.com/aqanovo/qarorlab/actions/workflows/daily_ingest.yml)
[![Tests](https://img.shields.io/badge/tests-33%20passed-success)](#testing)

**Live demo:** https://qarorlab.streamlit.app

---

## What Is QarorLab?

Most financial calculators assume you live in New York or Frankfurt. QarorLab is built for the actual reality of Uzbekistan:

- **UZS depreciation is a first-class citizen.** Every calculator accounts for it.
- **Official CBU FX data**, refreshed daily by GitHub Actions.
- **Nasiya (installment plans)** are reverse-engineered to expose the true APR — often 40–80% annualized.
- **$0/month hosting** — fully open-source, run entirely on free infrastructure.

### Who is it for?

| User | Question QarorLab answers |
|---|---|
| **Household** | "Should I put my savings in a UZS deposit or a USD deposit?" |
| **Household** | "Is this 12-month nasiya offer actually cheap or expensive?" |
| **Small business** | "If USD rises 20% and demand drops 10%, do I survive?" |
| **Researcher** | "What's the 12-month distribution of UZS/USD given historical volatility?" |

---

## Features

| Module | What it does |
|---|---|
| 📈 **FX Monitor** | Live CBU rates (USD, EUR, RUB, CNY, KZT) + historical charts |
| 🎲 **Monte Carlo Forecast** | GBM & bootstrap projections of UZS depreciation at 6/12/36 months |
| 🏦 **Deposit Comparator** | Break-even UZS depreciation for UZS-vs-USD deposit choice |
| 🧾 **Nasiya Calculator** | Reverse-engineer hidden APR via IRR; Fair/Expensive/Extreme verdict |
| 🏪 **Business Stress Tester** | Break-even & margin-of-safety under FX and demand shocks |
| 🌐 **i18n** | English · O'zbekcha · Русский |

---

## Architecture

```
┌─────────────────────┐
│  Central Bank of UZ │  (cbu.uz JSON API)
│  official FX rates  │
└──────────┬──────────┘
           │ daily cron 06:00 UTC
           ▼
┌─────────────────────┐
│  GitHub Actions     │  .github/workflows/daily_ingest.yml
│  - fetch            │
│  - validate         │
│  - upsert           │
│  - commit back      │
└──────────┬──────────┘
           ▼
┌─────────────────────┐       ┌─────────────────────┐
│  SQLite             │──────▶│  Parquet / CSV      │
│  data/qarorlab.db   │       │  exports/           │
└──────────┬──────────┘       └─────────────────────┘
           ▼
┌─────────────────────┐
│  Econometric Core   │  src/models/
│  - Volatility       │  - GBM + bootstrap MC
│  - Deposit/Loan     │  - Break-even
│  - Nasiya IRR       │  - Stress tester
│  - Break-even       │
└──────────┬──────────┘
           ▼
┌─────────────────────┐
│  Streamlit App      │  app/streamlit_app.py
│  EN · UZ · RU       │
└─────────────────────┘
```

**Design principles:**

1. **Idempotent ingestion.** `UNIQUE(ccy, rate_date)` constraint — reruns never duplicate.
2. **Graceful degradation.** Validation skips malformed records rather than crashing.
3. **Tested financial math.** All formulas have hand-computed expected values in `tests/`.
4. **Zero external cost.** GitHub Actions + Streamlit Community Cloud + SQLite = $0/month.

---

## Quick Start

### 1. Clone and install

```bash
git clone https://github.com/aqanovo/qarorlab.git
cd qarorlab
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Run the data pipeline once

```bash
python -m src.data_pipeline.run_ingest
```

This creates `data/qarorlab.db` with the last week's CBU FX rates and exports `exports/fx_rates.csv` + `.parquet`.

### 3. Run the dashboard

```bash
streamlit run app/streamlit_app.py
```

Open http://localhost:8501.

### 4. Run the tests

```bash
pytest -v
```

Expected: **33 passed** (12 from the data pipeline + 21 from the econometric models).

---

## Project Structure

```
qarorlab/
├── .github/workflows/daily_ingest.yml   # daily CBU FX ingest
├── app/
│   ├── i18n.py                          # EN / UZ / RU dictionary
│   └── streamlit_app.py                 # main dashboard
├── data/
│   └── qarorlab.db                      # SQLite (auto-updated daily)
├── exports/                             # Parquet / CSV snapshots
├── src/
│   ├── config.py                        # centralized paths + constants
│   ├── data_pipeline/
│   │   ├── cbu_client.py                # CBU JSON API client
│   │   ├── run_ingest.py                # CLI entry point
│   │   ├── storage.py                   # SQLite + Parquet export
│   │   └── validators.py                # schema validation
│   └── models/
│       ├── volatility.py                # log-returns, MC, fan chart
│       ├── deposit_loan.py              # deposit & loan comparators
│       ├── nasiya.py                    # IRR reverse-engineering
│       └── breakeven.py                 # business stress tester
├── tests/                               # pytest suite (33 tests)
├── LICENSE
├── pytest.ini
├── requirements.txt
└── README.md
```

---

## Methodology Notes

### FX volatility model

Daily log-returns $r_t = \ln(P_t / P_{t-1})$, where $P_t$ is the rate adjusted for CBU's `Nominal` field. Rolling volatility is annualized with $\sqrt{252}$. Two Monte Carlo methods:

- **GBM:** $\Delta \ln P = (\mu - \tfrac{1}{2}\sigma^2)\Delta t + \sigma \sqrt{\Delta t}\,Z$
- **Bootstrap:** sample $\Delta \ln P$ directly from the empirical return distribution (captures fat tails / regime shifts the Gaussian model misses).

### Deposit comparator

The break-even UZS depreciation $d^*$ satisfies

$$(1 + r_{\text{UZS}})^T = (1 + r_{\text{USD}})^T (1 + d^*)$$

so

$$d^* = \left(\frac{1 + r_{\text{UZS}}}{1 + r_{\text{USD}}}\right)^T - 1$$

If expected depreciation < $d^*$, UZS deposit wins; otherwise USD wins.

### Nasiya APR

Given price $P$, down payment $D$, monthly payment $m$, horizon $n$, financing $F = P - D$. Solve for monthly IRR $r$:

$$F = \sum_{t=1}^{n} \frac{m}{(1+r)^t}$$

Annualized APR: $(1+r)^{12} - 1$.

### Business stress tester

Monthly profit under FX shock $s_{\text{fx}}$ and demand shock $s_d$:

- Imported COGS rises by $(1 + s_{\text{fx}})$.
- Units sold change by $(1 + s_d)$.
- Break-even units = fixed costs / contribution margin per unit.

---

## Data Sources

| Source | URL | Notes |
|---|---|---|
| Central Bank of Uzbekistan | https://cbu.uz/uz/arkhiv-kursov-valyut/json/ | Free, official, no key |
| Uzbekistan Statistics Agency (SIAT) | https://siat.stat.uz | Public JSON/XML |
| UN Comtrade (optional) | https://comtradeplus.un.org | Free tier, 500 calls/day with key |

---

## Deployment

### Streamlit Community Cloud (recommended)

1. Fork this repo.
2. Go to https://share.streamlit.io and sign in with GitHub.
3. **New app** → select your fork → `app/streamlit_app.py` → **Deploy**.
4. Done. $0/month, HTTPS, auto-rebuild on push.

### GitHub Actions (already configured)

`.github/workflows/daily_ingest.yml` runs at **06:00 UTC daily** (11:00 Tashkent):

- Fetches CBU FX rates
- Validates, upserts into `data/qarorlab.db`
- Exports Parquet / CSV
- Commits the updated DB back to the repo

To trigger manually: **Actions → Daily CBU FX Ingest → Run workflow**.

---

## Testing

```bash
pytest -v
```

Coverage highlights:

- **Validators (5 tests):** missing keys, non-numeric rates, negative values, target filtering
- **Storage (4 tests):** insert, idempotency, filter by ccy, export
- **CBU client (3 tests):** mocked responses, non-list error, empty-target error
- **Volatility (7 tests):** log-return math, GBM, bootstrap, fan chart monotonicity
- **Deposit/Loan (5 tests):** break-even formula, UZS vs USD winner, compounding
- **Nasiya (5 tests):** zero-interest case, high-interest case, verdict thresholds
- **Business (5 tests):** baseline, FX shock, demand shock, margin of safety

---

## Roadmap

- [x] **Phase 1** — CBU FX ingest + SQLite + GitHub Actions
- [x] **Phase 2** — Volatility, Monte Carlo, deposit/loan, nasiya, stress tester
- [x] **Phase 3** — Streamlit dashboard with Plotly + EN/UZ/RU
- [x] **Phase 4** — Documentation, license, deployment
- [ ] **Phase 5 (planned)** — SIAT regional indicators (inflation, wages, GDP per capita)
- [ ] **Phase 6 (planned)** — UN Comtrade bilateral trade flows
- [ ] **Phase 7 (planned)** — PDF export of calculations
- [ ] **Phase 8 (planned)** — Telegram bot version

---

## Contributing

Issues and PRs welcome. Open an issue first for major changes so we can align on scope.

**Good first issues:**
- Add UZS/GBP/JPY currency support
- Add inflation-adjusted return metrics
- Add localization for Tajik / Kazakh
- Add PDF report export

---

## License

MIT — see [LICENSE](LICENSE).

---

## Citation

If you use QarorLab in research, cite:

```
Aqanovo. (2025). QarorLab: Open-source financial decision engine for Uzbekistan.
https://github.com/aqanovo/qarorlab
```

---

## Author

Built by an Economics & Data Science student as a portfolio project and as a genuine tool for Uzbek households and small businesses. Feedback: open an issue on GitHub.