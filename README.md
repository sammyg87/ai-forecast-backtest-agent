# AI Forecast Back-Test Agent (real SEC data)

**How accurate would each forecasting method have been, on a real company?**
This agent pulls a public company's reported quarterly results straight from SEC filings, back-tests four forecasting methods over 15 years, and has an AI agent pick the method it would trust for each line, with its reasoning. The output is an accuracy report and a forward forecast.

Built by **Samuel Gonzalez**, Farm Analyst moving into FP&A. Part of a series of finance agents, alongside my Flash Report, Rolling Forecast and GL Anomaly Hunter agents (see my GitHub profile).

---

## Why this matters

Every forecast rests on a method choice, but teams rarely measure how well that method has worked. Back-testing answers it with evidence: at each past quarter, pretend it's "today," forecast ahead, and score the result against what really happened.

## How it works

```
SEC EDGAR (free public API)
   │   quarterly Revenue, Cost of revenue, Operating income
   │   (handles tag changes over the years, filters out year-to-date figures, derives Q4 = FY - Q1-Q3)
   ▼
BACK-TEST (Python): 4 methods × every quarter × 1-4 quarters ahead → WAPE and bias
   ▼
AGENT LOOP (Claude + tools)
   get_scorecard ─► get_series ─► get_worst_misses ─► record_choice (method + rationale)
   ▼
Code computes the next 4 quarters with the chosen method
   ▼
Claude writes the memo ─► guardrail checks every $ and % against the data
```

| Method | Logic |
|---|---|
| `seasonal_naive` | Same quarter last year |
| `seasonal_growth` | Same quarter last year × trailing 4-quarter growth |
| `trailing_avg` | Average of the last 4 quarters |
| `last_value` | Most recent quarter repeated |

**WAPE** (weighted absolute percentage error) = total absolute miss ÷ total actuals. Lower is better. **Bias** shows the direction of the miss: + means over-forecast.

## Results: Limoneira Company (LMNR), 63 quarters, FY2011 to Jul 2026

Limoneira is a publicly traded citrus and avocado grower. All data comes from its public SEC filings.

| Metric | Best method | WAPE | Bias | Runner-up |
|---|---|---:|---:|---|
| Revenue | seasonal_naive | 14.3% | -2.7% | seasonal_growth, 17.4% |
| Cost of revenue | seasonal_naive | 12.5% | -4.5% | seasonal_growth, 15.5% |
| Operating income | seasonal_naive | 87.8% | +15.5% | trailing_avg, 104.7% |

_214 back-tests per method for each metric._

**What the agent concluded**
- **The simplest seasonal method won on every line.** Ag revenue is driven by harvest timing, so repeating last year's quarter beat growth-adjusted and averaging methods.
- **It separated method failure from business events.** The worst revenue and cost misses traced to level shifts (a 2019 reclassification and a 2026 step-down), not to the method itself.
- **It said when not to trust the numbers.** Operating income, the thin gap between two large lines, ran 88% error even for the best method. The agent flagged it as low-confidence and an upper bound.

**Excerpt from the agent's memo**

> **Simple methods break at regime shifts and on thin margins.** Reclassifications and step-downs drove the biggest revenue and cost misses. Operating income, the gap between two large lines, was far less predictable, so forecast its drivers and apply judgment.

See [`backtest_report_LMNR.md`](backtest_report_LMNR.md) for the full scorecard, memo and forward forecast.

### My analyst take

The back-test makes the case for **driver-based forecasting of operating income**: forecast revenue and costs separately, using acres, yield, price and cost per unit, rather than projecting the bottom line from its own history. One more thing to watch: seasonal naive copies last year's quarter as-is, so a one-time charge in that quarter carries straight into the forecast. The April-quarter operating loss forecast is worth checking against last year's footnotes for one-off items before anyone uses it.

## Run it yourself

```bash
pip3 install anthropic pandas requests
export ANTHROPIC_API_KEY="your-key"

python3 forecast_backtest_agent.py --ticker LMNR --email you@example.com
python3 forecast_backtest_agent.py --ticker CVGW --email you@example.com   # Calavo Growers
python3 forecast_backtest_agent.py --ticker LMNR --no-ai                   # back-test only, no API key
```

The SEC requires a contact email in each request. Downloaded data is cached as `sec_<TICKER>.json`. It works for any US public company that files XBRL financials.

## Files

| File | What it is |
|---|---|
| `forecast_backtest_agent.py` | Data pipeline, back-test engine, agent loop, memo, guardrail |
| `backtest_report_LMNR.md` | Full results for Limoneira |

## What I'd add next

- Driver-based operating income: forecast revenue and cost separately, then compare against the direct approach
- Adjust for one-time items (impairments, gains on sale) before back-testing
- A peer comparison: run the same test across several ag companies

## Tech

Python · pandas · SEC EDGAR XBRL API · Claude API (tool use) · Markdown output
