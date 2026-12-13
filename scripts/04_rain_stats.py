"""How much rain is normal? Daily precipitation at Vancouver Intl Airport -> web/data/rain.json

Source: Environment and Climate Change Canada, Historical Climate Data, station VANCOUVER INTL A
(Climate ID 1108395, stationID 51442). Rain plus melted snow, 2014-2025, rainy season = October to March.
Input: ../yvr-daily-precip-2014-2025.csv, the 12 yearly files joined (date, precipitation and flag columns), from
https://climate.weather.gc.ca/climate_data/bulk_data_e.html?format=csv&stationID=51442&Year=YYYY&Month=1&Day=1&timeframe=2
Run: uv run python scripts/04_rain_stats.py
"""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT.parent / "yvr-daily-precip-2014-2025.csv"
d = pd.read_csv(RAW)
p = d[d.Month.isin([10, 11, 12, 1, 2, 3])]["Total Precip (mm)"].dropna()
wet = p[p >= 0.2]                       # ECCC's usual definition of a day with precipitation
out = dict(
    wet_share=round(len(wet) / len(p), 3), median=round(wet.median(), 1), p90=round(wet.quantile(.9), 1),
    max=float(p.max()),
    # days per 182-day rainy season with at least N mm, N = 0..80
    days_at_least=[round((p >= max(n, 0.2)).mean() * 182, 1) for n in range(81)])
(ROOT / "web/data/rain.json").write_text(json.dumps(out))
print(len(p), "days;", {k: v for k, v in out.items() if k != "days_at_least"}, "| >=15, 25 mm:", out["days_at_least"][15], out["days_at_least"][25])
