# Forecast Back-Test — LIMONEIRA COMPANY (LMNR)

_Source: SEC EDGAR XBRL filings (10-Q / 10-K). Q4 derived as full year minus Q1–Q3._

## Memo
# LIMONEIRA (LMNR): Forecast-Accuracy Memo

**Takeaway:** Seasonal-naive (repeat the same quarter from last year) was the best method for all three metrics. I'd trust it for revenue and cost of revenue, with errors of 14.3% and 12.5%. I would not rely on it for operating income, where the error was 87.8%.

**WAPE** is the total absolute miss divided by total actuals. Lower is better, and 14% means forecasts were off by about 14% of actual volume.

## Revenue: seasonal naive
- **Back-test:** WAPE 14.3%, bias -2.7% (slight under-forecast).
- **Why:** It had the lowest error, was stable across horizons, and seasonality is strong. The worst misses were regime shifts (the 2019 reclassification and the 2026 drop), not method flaws.
- **Next 4 quarters (Oct-26 to Jul-27):** $42.8M, $18.2M, $23.9M, $43.8M.

## Cost of revenue: seasonal naive
- **Back-test:** WAPE 12.5%, bias -4.5%.
- **Why:** It had the lowest error and was flat across horizons. Seasonal growth had the opposite bias but higher error. The worst misses were the 2019 level shift and the 2026 step-down.
- **Next 4 quarters:** $47.6M, $23.0M, $23.2M, $37.3M.

## Operating income: seasonal naive
- **Back-test:** WAPE 87.8%, bias +15.5% (over-forecast).
- **Why:** It was the best of a poor set (the others scored 105–132%). It captures the recurring losses in the Jan and Oct quarters and the stronger July quarter.
- **Next 4 quarters:** -$11.1M, -$10.6M, -$21.7M, -$3.0M.
- **Caution:** Low confidence. Treat these as an upper bound, given the recent run of losses.

## Lessons for analysts
1. **Simple methods win when seasonality dominates.** Repeating last year's quarter beat growth-adjusted and averaging methods on every metric. Last-value looked fine only at the 4-quarter horizon, where it effectively matches seasonal naive.
2. **Simple methods break at regime shifts and on thin margins.** Reclassifications and step-downs drove the biggest revenue and cost misses. Operating income, the gap between two large lines, was far less predictable, so forecast its drivers and apply judgment.

## Accuracy scorecard (lower WAPE is better)

### Revenue  ·  63 quarters, 2011-01-31 to 2026-07-31

| Method | WAPE | Bias | 1Q ahead | 4Q ahead | Tests |
|---|---:|---:|---:|---:|---:|
| seasonal_naive ✅ | 14.3% | -2.7% | 14.6% | 14.1% | 214 |
| seasonal_growth | 17.4% | +4.4% | 16.4% | 18.9% | 214 |
| trailing_avg | 21.4% | -3.0% | 20.6% | 22.4% | 214 |
| last_value | 26.8% | -1.8% | 29.5% | 14.1% | 214 |

### Cost of revenue  ·  63 quarters, 2011-01-31 to 2026-07-31

| Method | WAPE | Bias | 1Q ahead | 4Q ahead | Tests |
|---|---:|---:|---:|---:|---:|
| seasonal_naive ✅ | 12.5% | -4.5% | 12.8% | 12.3% | 214 |
| seasonal_growth | 15.5% | +4.5% | 13.4% | 17.1% | 214 |
| trailing_avg | 16.4% | -4.5% | 15.3% | 17.5% | 214 |
| last_value | 19.1% | -2.5% | 19.7% | 12.3% | 214 |

### Operating income  ·  63 quarters, 2011-01-31 to 2026-07-31

| Method | WAPE | Bias | 1Q ahead | 4Q ahead | Tests |
|---|---:|---:|---:|---:|---:|
| seasonal_naive ✅ | 87.8% | +15.5% | 86.3% | 89.8% | 214 |
| trailing_avg | 104.7% | +13.6% | 103.6% | 104.9% | 214 |
| last_value | 130.0% | +8.2% | 132.6% | 89.8% | 214 |
| seasonal_growth | 132.1% | +39.7% | 130.5% | 130.7% | 214 |

## Chosen methods and forward forecast

| Metric | Method | Why | Q+1 | Q+2 | Q+3 | Q+4 |
|---|---|---|---:|---:|---:|---:|
| Revenue | seasonal_naive | Lowest WAPE (14.3%) with small bias (-2.7%) and stable across horizons. Worst misses are regime shifts (2019 reclassification, 2026 drop), not method flaws. Seasonality is strong, so ignoring it hurts. | $42.8M (2026-10-31) | $18.2M (2027-01-31) | $23.9M (2027-04-30) | $43.8M (2027-07-31) |
| Cost of revenue | seasonal_naive | Lowest WAPE (12.5%) and flat across horizons. Its bias is mildly negative (-4.5%), but seasonal_growth has the opposite bias and a higher error. Worst misses came from the 2019 level shift and the 2026 step-down. | $47.6M (2026-10-31) | $23.0M (2027-01-31) | $23.2M (2027-04-30) | $37.3M (2027-07-31) |
| Operating income | seasonal_naive | Best of a poor set (WAPE 88%, versus 105–132% for the others). It captures the recurring pattern of losses in the Jan and Oct quarters and a profit in Jul. It over-forecasts by about 15%, so treat the output as low-confidence and as an upper bound, given the recent run of losses. | -$11.1M (2026-10-31) | -$10.6M (2027-01-31) | -$21.7M (2027-04-30) | -$3.0M (2027-07-31) |
