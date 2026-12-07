#!/usr/bin/env python3
"""
Daily & Nocturnal Weather Downloader for Yeo Valley / Bishop Sutton
Fetches daily mean/max/min temperature, relative humidity, wind speed, and rainfall,
plus dusk-to-dawn nocturnal summaries (ideal for bat activity correlation) from
Open-Meteo (free, no API key, CC BY 4.0).

Uses Python standard library only (runs directly with macOS python3 or Docker).

Usage examples:
    python3 fetch_weather.py --start 2026-05-01
    python3 fetch_weather.py --start 2026-08-01 --end 2026-10-31 --out data/bishop_sutton_weather_daily.csv
"""

import argparse
from collections import defaultdict
import csv
from datetime import date, datetime, timedelta
import json
import math
import os
import statistics
import sys
from typing import Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# Default coordinates: Bishop Sutton / Yeo Valley, Bath & North East Somerset, UK
DEFAULT_LAT = 51.325
DEFAULT_LON = -2.675
DEFAULT_TIMEZONE = "Europe/London"
DEFAULT_OUT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "data",
    "bishop_sutton_weather_daily.csv",
)

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

HOURLY_VARS = [
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "wind_gusts_10m",
    "rain",
    "precipitation",
    "surface_pressure",
    "cloud_cover",
]

CSV_COLUMNS = [
    "date",
    "temp_mean_c",
    "temp_max_c",
    "temp_min_c",
    "humidity_mean_pct",
    "humidity_max_pct",
    "humidity_min_pct",
    "wind_mean_mps",
    "wind_max_mps",
    "wind_min_mps",
    "wind_gust_max_mps",
    "rain_mm",
    "precip_mm",
    "pressure_mean_hpa",
    "cloud_cover_mean_pct",
    "sunrise",
    "sunset",
    "night_temp_mean_c",
    "night_temp_min_c",
    "night_humidity_mean_pct",
    "night_wind_mean_mps",
    "night_wind_max_mps",
    "night_rain_mm",
    "source",
]


def _http_get_json(url: str, params: Optional[Dict] = None, timeout: int = 30) -> dict:
    """Performs an HTTP GET request and decodes JSON using Python stdlib."""
    if params:
        query = urlencode(params, doseq=True)
        full_url = f"{url}?{query}"
    else:
        full_url = url

    req = Request(full_url, headers={"User-Agent": "yeo-acoupi-weather-fetcher/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    return json.loads(raw)


def _round_or_blank(val: Optional[float], digits: int = 2) -> str:
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return ""
    return f"{round(val, digits):.{digits}f}"


def _clean_nums(values: List[Optional[float]]) -> List[float]:
    return [float(v) for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]


def _fetch_open_meteo_hourly_and_sun(
    lat: float,
    lon: float,
    start_date: date,
    end_date: date,
    tz: str,
) -> Tuple[Dict[str, dict], Dict[str, Tuple[str, str]], Dict[str, str]]:
    """
    Fetches hourly weather observations and daily sunrise/sunset from Open-Meteo.
    Uses Archive API for finalized historical data and automatically bridges the
    most recent ~5 days using the Forecast API (past_days).
    """
    fetch_end = end_date + timedelta(days=1)
    today = date.today()
    archive_cutoff = today - timedelta(days=5)

    hourly_by_iso: Dict[str, dict] = {}
    sun_by_day: Dict[str, Tuple[str, str]] = {}
    source_by_day: Dict[str, str] = {}

    def _ingest_payload(payload: dict, source_label: str, overwrite: bool = True):
        hourly = payload.get("hourly") or {}
        times = hourly.get("time") or []
        for idx, ts in enumerate(times):
            temp_list = hourly.get("temperature_2m") or []
            if idx >= len(temp_list) or temp_list[idx] is None:
                continue
            if not overwrite and ts in hourly_by_iso:
                continue
            row = {}
            for var in HOURLY_VARS:
                arr = hourly.get(var) or []
                row[var] = arr[idx] if idx < len(arr) else None
            hourly_by_iso[ts] = row
            day_key = ts[:10]
            if overwrite or day_key not in source_by_day:
                source_by_day[day_key] = source_label

        daily = payload.get("daily") or {}
        d_times = daily.get("time") or []
        sunrises = daily.get("sunrise") or []
        sunsets = daily.get("sunset") or []
        for idx, d_str in enumerate(d_times):
            sr = sunrises[idx] if idx < len(sunrises) else ""
            ss = sunsets[idx] if idx < len(sunsets) else ""
            if overwrite or d_str not in sun_by_day:
                sun_by_day[d_str] = (sr or "", ss or "")

    # 1. Fetch Forecast API bridge first (if requested window enters the recent 10-day zone)
    if fetch_end > archive_cutoff:
        past_days = min(92, max(10, (today - max(start_date, today - timedelta(days=90))).days + 1))
        fc_params = {
            "latitude": lat,
            "longitude": lon,
            "hourly": ",".join(HOURLY_VARS),
            "daily": "sunrise,sunset",
            "wind_speed_unit": "ms",
            "timezone": tz,
            "past_days": past_days,
            "forecast_days": 2,
        }
        fc_payload = _http_get_json(OPEN_METEO_FORECAST_URL, fc_params)
        _ingest_payload(fc_payload, "open-meteo-forecast", overwrite=True)

    # 2. Fetch Archive API (overwrites forecast wherever finalized ERA5 data exists)
    if start_date <= archive_cutoff:
        arch_end = min(fetch_end, archive_cutoff)
        arch_params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": start_date.isoformat(),
            "end_date": arch_end.isoformat(),
            "hourly": ",".join(HOURLY_VARS),
            "daily": "sunrise,sunset",
            "wind_speed_unit": "ms",
            "timezone": tz,
        }
        arch_payload = _http_get_json(OPEN_METEO_ARCHIVE_URL, arch_params)
        _ingest_payload(arch_payload, "open-meteo-archive", overwrite=True)

    return hourly_by_iso, sun_by_day, source_by_day


def aggregate_daily_and_nocturnal(
    hourly_by_iso: Dict[str, dict],
    sun_by_day: Dict[str, Tuple[str, str]],
    source_by_day: Dict[str, str],
    start_date: date,
    end_date: date,
) -> List[Dict[str, str]]:
    """
    Aggregates hourly Open-Meteo records into full-day (mean/max/min) and
    nocturnal dusk-to-dawn (sunset[D] .. sunrise[D+1]) daily summary rows.
    """
    hours_by_day: Dict[str, List[Tuple[datetime, dict]]] = defaultdict(list)
    for ts_str, rec in sorted(hourly_by_iso.items()):
        try:
            dt = datetime.fromisoformat(ts_str)
        except ValueError:
            continue
        hours_by_day[ts_str[:10]].append((dt, rec))

    rows: List[Dict[str, str]] = []
    cur = start_date
    while cur <= end_date:
        d_str = cur.isoformat()
        next_d_str = (cur + timedelta(days=1)).isoformat()
        day_entries = hours_by_day.get(d_str, [])
        if not day_entries:
            cur += timedelta(days=1)
            continue

        day_recs = [rec for _, rec in day_entries]
        temps = _clean_nums([r.get("temperature_2m") for r in day_recs])
        hums = _clean_nums([r.get("relative_humidity_2m") for r in day_recs])
        winds = _clean_nums([r.get("wind_speed_10m") for r in day_recs])
        gusts = _clean_nums([r.get("wind_gusts_10m") for r in day_recs])
        rains = _clean_nums([r.get("rain") for r in day_recs])
        precips = _clean_nums([r.get("precipitation") for r in day_recs])
        press = _clean_nums([r.get("surface_pressure") for r in day_recs])
        clouds = _clean_nums([r.get("cloud_cover") for r in day_recs])

        sunrise_iso, sunset_iso = sun_by_day.get(d_str, ("", ""))
        next_sunrise_iso, _ = sun_by_day.get(next_d_str, ("", ""))

        try:
            night_start = datetime.fromisoformat(sunset_iso) if sunset_iso else datetime(cur.year, cur.month, cur.day, 20, 0)
        except ValueError:
            night_start = datetime(cur.year, cur.month, cur.day, 20, 0)
        try:
            nxt = cur + timedelta(days=1)
            night_end = datetime.fromisoformat(next_sunrise_iso) if next_sunrise_iso else datetime(nxt.year, nxt.month, nxt.day, 5, 0)
        except ValueError:
            nxt = cur + timedelta(days=1)
            night_end = datetime(nxt.year, nxt.month, nxt.day, 5, 0)

        night_candidates = day_entries + hours_by_day.get(next_d_str, [])
        night_recs = [rec for dt, rec in night_candidates if night_start <= dt <= night_end]
        n_temps = _clean_nums([r.get("temperature_2m") for r in night_recs])
        n_hums = _clean_nums([r.get("relative_humidity_2m") for r in night_recs])
        n_winds = _clean_nums([r.get("wind_speed_10m") for r in night_recs])
        n_rains = _clean_nums([r.get("rain") for r in night_recs])

        rows.append({
            "date": d_str,
            "temp_mean_c": _round_or_blank(statistics.fmean(temps) if temps else None, 2),
            "temp_max_c": _round_or_blank(max(temps) if temps else None, 2),
            "temp_min_c": _round_or_blank(min(temps) if temps else None, 2),
            "humidity_mean_pct": _round_or_blank(statistics.fmean(hums) if hums else None, 1),
            "humidity_max_pct": _round_or_blank(max(hums) if hums else None, 1),
            "humidity_min_pct": _round_or_blank(min(hums) if hums else None, 1),
            "wind_mean_mps": _round_or_blank(statistics.fmean(winds) if winds else None, 2),
            "wind_max_mps": _round_or_blank(max(winds) if winds else None, 2),
            "wind_min_mps": _round_or_blank(min(winds) if winds else None, 2),
            "wind_gust_max_mps": _round_or_blank(max(gusts) if gusts else None, 2),
            "rain_mm": _round_or_blank(sum(rains) if rains else None, 2),
            "precip_mm": _round_or_blank(sum(precips) if precips else None, 2),
            "pressure_mean_hpa": _round_or_blank(statistics.fmean(press) if press else None, 1),
            "cloud_cover_mean_pct": _round_or_blank(statistics.fmean(clouds) if clouds else None, 1),
            "sunrise": sunrise_iso[-5:] if len(sunrise_iso) >= 5 else sunrise_iso,
            "sunset": sunset_iso[-5:] if len(sunset_iso) >= 5 else sunset_iso,
            "night_temp_mean_c": _round_or_blank(statistics.fmean(n_temps) if n_temps else None, 2),
            "night_temp_min_c": _round_or_blank(min(n_temps) if n_temps else None, 2),
            "night_humidity_mean_pct": _round_or_blank(statistics.fmean(n_hums) if n_hums else None, 1),
            "night_wind_mean_mps": _round_or_blank(statistics.fmean(n_winds) if n_winds else None, 2),
            "night_wind_max_mps": _round_or_blank(max(n_winds) if n_winds else None, 2),
            "night_rain_mm": _round_or_blank(sum(n_rains) if n_rains else None, 2),
            "source": source_by_day.get(d_str, "open-meteo"),
        })

        cur += timedelta(days=1)

    return rows


def write_weather_csv(rows: List[Dict[str, str]], out_path: str) -> None:
    """Writes daily weather rows to CSV, creating parent directories if needed."""
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    default_end = (date.today() - timedelta(days=1)).isoformat()
    parser = argparse.ArgumentParser(
        description="Download daily (mean/max/min) + nocturnal weather CSV for Bishop Sutton / Yeo Valley."
    )
    parser.add_argument("--lat", type=float, default=DEFAULT_LAT, help=f"Latitude (default: {DEFAULT_LAT})")
    parser.add_argument("--lon", type=float, default=DEFAULT_LON, help=f"Longitude (default: {DEFAULT_LON})")
    parser.add_argument("--timezone", default=DEFAULT_TIMEZONE, help=f"IANA timezone (default: {DEFAULT_TIMEZONE})")
    parser.add_argument("--start", default="2026-05-01", help="Start date YYYY-MM-DD (default: 2026-05-01)")
    parser.add_argument("--end", default=default_end, help=f"End date YYYY-MM-DD (default: yesterday {default_end})")
    parser.add_argument("--out", default=DEFAULT_OUT, help=f"Output CSV path (default: {DEFAULT_OUT})")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)

    try:
        start_d = date.fromisoformat(args.start)
        end_d = date.fromisoformat(args.end)
    except ValueError as e:
        print(f"Invalid date format (expected YYYY-MM-DD): {e}", file=sys.stderr)
        return 1

    if start_d > end_d:
        print(f"Start date {start_d} is after end date {end_d}.", file=sys.stderr)
        return 1

    print(f"Fetching Open-Meteo weather for ({args.lat}, {args.lon}) from {start_d} to {end_d}...")
    try:
        hourly_by_iso, sun_by_day, source_by_day = _fetch_open_meteo_hourly_and_sun(
            lat=args.lat,
            lon=args.lon,
            start_date=start_d,
            end_date=end_d,
            tz=args.timezone,
        )
    except (URLError, HTTPError, TimeoutError, OSError) as e:
        print(f"Error fetching Open-Meteo data: {e}", file=sys.stderr)
        return 1

    rows = aggregate_daily_and_nocturnal(
        hourly_by_iso=hourly_by_iso,
        sun_by_day=sun_by_day,
        source_by_day=source_by_day,
        start_date=start_d,
        end_date=end_d,
    )

    if not rows:
        print("No weather rows returned for the requested date range.", file=sys.stderr)
        return 1

    write_weather_csv(rows, args.out)
    print(f"Saved {len(rows)} daily weather rows to {args.out}")
    print(f"Date range: {rows[0]['date']} -> {rows[-1]['date']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
