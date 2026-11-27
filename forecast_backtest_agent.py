"""
Forecast Back-Test Agent (real public data from SEC EDGAR)
----------------------------------------------------------
How accurate would each forecasting method have been for a real company?

  1. DATA: downloads a public company's reported quarterly financials from the SEC
     (free, no API key) and builds clean quarterly series for Revenue, Cost of
     revenue and Operating income. Q4 is derived as full year minus Q1-Q3.
  2. BACK-TEST (code): at every past quarter, pretends it's "today", forecasts the
     next 4 quarters with 4 methods, and scores each against what really happened.
  3. AGENT (Claude + tools): studies the scorecard and the worst misses, picks the
     best method per metric with its reasoning, and code produces the forward
     4-quarter forecast with that method.
  4. MEMO: Claude writes an accuracy report; a guardrail checks every $ and %.

Usage:
  pip3 install anthropic pandas requests
  export ANTHROPIC_API_KEY=sk-ant-...
  python3 forecast_backtest_agent.py --ticker LMNR --email you@example.com
  python3 forecast_backtest_agent.py --ticker CVGW --email you@example.com --no-ai

The SEC asks every request to identify itself with a name and email (User-Agent).
Downloaded data is cached as sec_<TICKER>.json so you only download once.
"""

import argparse
import json
import os
import re
from datetime import date, timedelta

import pandas as pd

MODEL = "claude-sonnet-5-5"
MAX_AGENT_TURNS = 30
HORIZON = 4          # quarters ahead
MIN_HISTORY = 8      # quarters of history before the first back-test
METRICS = {          # metric -> XBRL tags to try (companies change tags over the years)
    "Revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
                "SalesRevenueGoodsNet"],
    "Cost of revenue": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold",
                        "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization"],
    "Operating income": ["OperatingIncomeLoss"],
}
METHODS = {
    "seasonal_naive": "Same quarter last year.",
    "seasonal_growth": "Same quarter last year x (last 4 quarters / prior 4 quarters) growth.",
    "trailing_avg": "Average of the last 4 quarters (ignores seasonality).",
    "last_value": "Most recent quarter repeated.",
}


# ---------------- 1. DATA ----------------
def fetch_company_facts(ticker: str, email: str) -> dict:
    cache = f"sec_{ticker.upper()}.json"
    if os.path.exists(cache):
        with open(cache) as f:
            return json.load(f)
    import requests
    headers = {"User-Agent": f"Finance agent project {email}"}
    tickers = requests.get("https://www.sec.gov/files/company_tickers.json", headers=headers, timeout=30)
    tickers.raise_for_status()
    match = [v for v in tickers.json().values() if v["ticker"].upper() == ticker.upper()]
    if not match:
        raise SystemExit(f"Ticker {ticker} not found at the SEC.")
    cik = int(match[0]["cik_str"])
    r = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", headers=headers, timeout=60)
    r.raise_for_status()
    data = r.json()
    with open(cache, "w") as f:
        json.dump(data, f)
    return data


def quarterly_series(facts: dict, tags: list[str]) -> pd.Series:
    """Clean quarterly values from XBRL facts. Earlier tags in the list win ties."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    periods: dict[tuple[str, str], tuple[int, str, float]] = {}  # (start,end) -> (priority, filed, val)
    for prio, tag in enumerate(tags):
        for f in gaap.get(tag, {}).get("units", {}).get("USD", []):
            if "start" not in f or f.get("form") not in ("10-Q", "10-K", "10-Q/A", "10-K/A"):
                continue
            key = (f["start"], f["end"])
            cand = (prio, f.get("filed", ""), float(f["val"]))
            old = periods.get(key)
            # keep the highest-priority tag; within a tag, the latest filing (restatements)
            if old is None or cand[0] < old[0] or (cand[0] == old[0] and cand[1] > old[1]):
                periods[key] = cand

    def days(s, e):
        return (date.fromisoformat(e) - date.fromisoformat(s)).days

    quarters = {e: v for (s, e), (_, _, v) in periods.items() if 80 <= days(s, e) <= 100}
    q_spans = {e: s for (s, e) in periods if 80 <= days(s, e) <= 100}
    # derive missing Q4s: full year minus the three quarters inside it
    for (s, e), (_, _, v) in periods.items():
        if not 350 <= days(s, e) <= 380 or e in quarters:
            continue
        inside = [qe for qe, qs in q_spans.items() if qs >= s and qe < e]
        if len(inside) == 3:
            quarters[e] = v - sum(quarters[q] for q in inside)
    s = pd.Series(quarters, dtype=float)
    s.index = pd.to_datetime(s.index)
    s = s.sort_index()
    # keep only a continuous run of quarters (gaps break the back-test)
    gaps = s.index.to_series().diff().dt.days.fillna(91)
    breaks = gaps[gaps > 100].index
    if len(breaks):
        s = s[s.index >= breaks[-1]]
    return s


# ---------------- 2. BACK-TEST (code) ----------------
def forecast(hist: pd.Series, method: str, h: int) -> float:
    y = hist.values
    if method == "seasonal_naive":
        return float(y[len(y) - 4 + ((h - 1) % 4)])
    if method == "seasonal_growth":
        last4, prior4 = y[-4:].sum(), y[-8:-4].sum()
        g = last4 / prior4 if prior4 > 0 and last4 > 0 else 1.0
        return float(y[len(y) - 4 + ((h - 1) % 4)] * g)
    if method == "trailing_avg":
        return float(y[-4:].mean())
    if method == "last_value":
        return float(y[-1])
    raise ValueError(f"Unknown method {method}")


def backtest(s: pd.Series) -> pd.DataFrame:
    rows = []
    for t in range(MIN_HISTORY - 1, len(s) - 1):
        hist = s.iloc[: t + 1]
        for h in range(1, HORIZON + 1):
            if t + h >= len(s):
                break
            actual = float(s.iloc[t + h])
            for m in METHODS:
                fc = forecast(hist, m, h)
                rows.append({"origin": s.index[t].date().isoformat(), "target": s.index[t + h].date().isoformat(),
                             "h": h, "method": m, "forecast": fc, "actual": actual, "error": fc - actual})
    return pd.DataFrame(rows)


def scorecard(bt: pd.DataFrame) -> list[dict]:
    """WAPE = total absolute error / total absolute actuals (lower is better). Bias: + means over-forecast."""
    out = []
    for m, g in bt.groupby("method"):
        denom = g["actual"].abs().sum()
        out.append({"method": m,
                    "wape_pct": round(g["error"].abs().sum() / denom * 100, 1) if denom else None,
                    "bias_pct": round(g["error"].sum() / denom * 100, 1) if denom else None,
                    "wape_by_horizon_pct": {int(h): round(gh["error"].abs().sum() / gh["actual"].abs().sum() * 100, 1)
                                            for h, gh in g.groupby("h") if gh["actual"].abs().sum()},
                    "tests": int(len(g))})
    return sorted(out, key=lambda r: (r["wape_pct"] is None, r["wape_pct"]))


# ---------------- 3. AGENT ----------------
class Tools:
    def __init__(self, series: dict, bts: dict):
        self.series, self.bts = series, bts
        self.choices: dict[str, dict] = {}

    def get_scorecard(self, metric):
        return {"metric": metric, "scorecard": scorecard(self.bts[metric])}

    def get_series(self, metric):
        s = self.series[metric]
        return {"metric": metric, "quarters": {d.date().isoformat(): round(v) for d, v in s.items()}}

    def get_worst_misses(self, metric, method):
        g = self.bts[metric]
        g = g[(g["method"] == method) & (g["h"] == 1)].copy()
        g["abs_pct"] = (g["error"].abs() / g["actual"].abs() * 100).round(1)
        cols = ["origin", "target", "forecast", "actual", "abs_pct"]
        return {"metric": metric, "method": method,
                "worst_next_quarter_misses": g.nlargest(5, "abs_pct")[cols].round(0).to_dict("records")}

    def record_choice(self, metric, method, rationale):
        if metric not in self.series:
            raise ValueError(f"Unknown metric. Use one of {list(self.series)}")
        if method not in METHODS:
            raise ValueError(f"Unknown method. Use one of {list(METHODS)}")
        s = self.series[metric]
        nxt = []
        last = s.index[-1]
        for h in range(1, HORIZON + 1):
            q_end = last + pd.DateOffset(months=3 * h) + pd.offsets.MonthEnd(0)
            nxt.append({"quarter_ending": q_end.date().isoformat(), "forecast": round(forecast(s, method, h))})
        sc = {r["method"]: r for r in scorecard(self.bts[metric])}[method]
        self.choices[metric] = {"method": method, "rationale": rationale, "backtest_wape_pct": sc["wape_pct"],
                                "backtest_bias_pct": sc["bias_pct"], "next_4_quarters": nxt}
        return {"saved": True, **self.choices[metric]}


TOOL_DEFS = [
    {"name": "get_scorecard", "description": "Back-test accuracy of each method for a metric: WAPE (lower is better), "
     "bias (+ = over-forecast), WAPE by quarters ahead, number of tests.",
     "input_schema": {"type": "object", "properties": {"metric": {"type": "string"}}, "required": ["metric"]}},
    {"name": "get_series", "description": "The metric's actual quarterly values (USD).",
     "input_schema": {"type": "object", "properties": {"metric": {"type": "string"}}, "required": ["metric"]}},
    {"name": "get_worst_misses", "description": "The 5 worst next-quarter misses for a method, to see when and why it failed.",
     "input_schema": {"type": "object", "properties": {"metric": {"type": "string"},
                      "method": {"type": "string", "enum": list(METHODS)}}, "required": ["metric", "method"]}},
    {"name": "record_choice", "description": "Choose the forecasting method for a metric. Code computes the next 4 quarters.",
     "input_schema": {"type": "object", "properties": {"metric": {"type": "string"},
                      "method": {"type": "string", "enum": list(METHODS)},
                      "rationale": {"type": "string", "description": "1-2 sentences citing the evidence."}},
                      "required": ["metric", "method", "rationale"]}},
]


def run_agent(tools: Tools, company: str) -> None:
    import anthropic

    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": f"""You are an FP&A analyst testing forecasting methods on
{company}'s real reported quarterly results (SEC filings).

Metrics: {list(tools.series)}. Methods: {json.dumps(METHODS)}

For EACH metric: check the scorecard, look at the series and the worst misses of the top methods,
then call record_choice with the method you'd trust and why. The lowest error isn't automatically the
answer: weigh bias, accuracy further out, and whether misses were one-off events. Never compute
forecasts yourself. When every metric has a choice, reply DONE."""}]
    for _ in range(MAX_AGENT_TURNS):
        resp = client.messages.create(model=MODEL, max_tokens=4000, tools=TOOL_DEFS, messages=messages)
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            break
        results = []
        for b in resp.content:
            if b.type != "tool_use":
                continue
            try:
                i = b.input
                out = {"get_scorecard": lambda: tools.get_scorecard(i["metric"]),
                       "get_series": lambda: tools.get_series(i["metric"]),
                       "get_worst_misses": lambda: tools.get_worst_misses(i["metric"], i["method"]),
                       "record_choice": lambda: tools.record_choice(i["metric"], i["method"], i["rationale"])}[b.name]()
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out, default=str)})
            except Exception as e:
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": f"Error: {e}", "is_error": True})
        messages.append({"role": "user", "content": results})
    for m in tools.series:  # safety net: default to the lowest-error method
        if m not in tools.choices:
            best = scorecard(tools.bts[m])[0]["method"]
            tools.record_choice(m, best, "Default: lowest back-test error (agent did not choose).")


def choose_by_rules(tools: Tools) -> None:
    for m in tools.series:
        best = scorecard(tools.bts[m])[0]
        tools.record_choice(m, best["method"], f"Lowest back-test error ({best['wape_pct']}% WAPE).")


# ---------------- 4. MEMO + GUARDRAIL ----------------
def write_memo(facts: dict) -> str:
    import anthropic

    client = anthropic.Anthropic()
    prompt = f"""Write a short forecast-accuracy memo for an FP&A audience about {facts['company']}.

Rules:
- Use ONLY the facts below; never calculate new numbers. Show dollars in $M with one decimal.
- Open with the one-line takeaway: which methods you'd trust, and how accurate they were.
- For each metric: the chosen method, its back-test error and bias, why it was chosen, and its next-4-quarter forecast.
- Close with 2 lessons an analyst should take from this (e.g. when simple methods win, where they break).
- Under 300 words, Markdown, plain business English. Explain WAPE once in plain words.

FACTS:
{json.dumps(facts, indent=1, default=str)}"""
    resp = client.messages.create(model=MODEL, max_tokens=1500, messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in resp.content if b.type == "text")


def guardrail(text: str, facts: dict) -> list[str]:
    nums = []

    def walk(x):
        if isinstance(x, dict):
            [walk(v) for v in x.values()]
        elif isinstance(x, list):
            [walk(v) for v in x]
        elif isinstance(x, (int, float)) and not isinstance(x, bool):
            nums.append(abs(float(x)))
    walk(facts)
    bad = []
    for m in re.finditer(r"\$\s?([\d,]+(?:\.\d+)?)\s?([KkMmBb])?(?![A-Za-z])", text):
        mult = {"k": 1e3, "m": 1e6, "b": 1e9}.get((m.group(2) or "").lower(), 1)
        val = float(m.group(1).replace(",", "")) * mult
        if not any(abs(val - n) <= max(0.06 * mult, val * 0.03, 1) for n in nums):
            bad.append(m.group(0).strip())
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s?%", text):
        val = float(m.group(1))
        if not any(abs(val - n) <= 0.15 for n in nums):
            bad.append(m.group(0).strip())
    return sorted(set(bad))


# ---------------- 5. REPORT ----------------
def usd_m(x):
    return f"{'-' if x < 0 else ''}${abs(x) / 1e6:,.1f}M"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticker", default="LMNR")
    ap.add_argument("--email", default=os.environ.get("SEC_EMAIL", ""))
    ap.add_argument("--no-ai", action="store_true")
    args = ap.parse_args()
    if not args.email and not os.path.exists(f"sec_{args.ticker.upper()}.json"):
        raise SystemExit("The SEC requires a contact email: add --email you@example.com")

    raw = fetch_company_facts(args.ticker, args.email)
    company = raw.get("entityName", args.ticker.upper())
    series, bts = {}, {}
    for metric, tags in METRICS.items():
        s = quarterly_series(raw, tags)
        if len(s) < MIN_HISTORY + 2:
            print(f"Skipping {metric}: only {len(s)} continuous quarters found.")
            continue
        series[metric], bts[metric] = s, backtest(s)
    if not series:
        raise SystemExit("Not enough quarterly data to back-test. Try another ticker.")

    print(f"{company}: " + ", ".join(f"{m} {len(s)} quarters ({s.index[0].date()} to {s.index[-1].date()})"
                                     for m, s in series.items()))
    tools = Tools(series, bts)
    choose_by_rules(tools) if args.no_ai else run_agent(tools, company)

    facts = {"company": company, "ticker": args.ticker.upper(),
             "data_range": {m: [s.index[0].date().isoformat(), s.index[-1].date().isoformat(), len(s)]
                            for m, s in series.items()},
             "scorecards": {m: scorecard(bts[m]) for m in series},
             "choices": tools.choices}

    memo, warn = "_Memo skipped (--no-ai)._", ""
    if not args.no_ai:
        memo = write_memo(facts)
        bad = guardrail(memo, facts)
        if bad:
            warn = f"\n> ⚠️ **Check these** — not found in the data: {', '.join(bad)}\n"

    parts = [f"# Forecast Back-Test — {company} ({args.ticker.upper()})", "",
             "_Source: SEC EDGAR XBRL filings (10-Q / 10-K). Q4 derived as full year minus Q1–Q3._", "",
             "## Memo", memo, warn, "## Accuracy scorecard (lower WAPE is better)"]
    for m in series:
        d = facts["data_range"][m]
        parts += ["", f"### {m}  ·  {d[2]} quarters, {d[0]} to {d[1]}", "",
                  "| Method | WAPE | Bias | 1Q ahead | 4Q ahead | Tests |", "|---|---:|---:|---:|---:|---:|"]
        for r in facts["scorecards"][m]:
            hz = r["wape_by_horizon_pct"]
            pick = " ✅" if tools.choices[m]["method"] == r["method"] else ""
            parts.append(f"| {r['method']}{pick} | {r['wape_pct']}% | {r['bias_pct']:+}% | {hz.get(1, '—')}% | "
                         f"{hz.get(4, '—')}% | {r['tests']} |")
    parts += ["", "## Chosen methods and forward forecast", "",
              "| Metric | Method | Why | " + " | ".join(f"Q+{h}" for h in range(1, HORIZON + 1)) + " |",
              "|---|---|---|" + "---:|" * HORIZON]
    for m, c in tools.choices.items():
        fc = " | ".join(f"{usd_m(q['forecast'])} ({q['quarter_ending']})" for q in c["next_4_quarters"])
        parts.append(f"| {m} | {c['method']} | {c['rationale']} | {fc} |")
    report = "\n".join(parts) + "\n"

    out = f"backtest_report_{args.ticker.upper()}.md"
    with open(out, "w") as f:
        f.write(report)
    print(report)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
