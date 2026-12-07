"""
Data Explorer for Yeo Acoupi
Interactive analytical panels combining daily bioacoustic detections per device
with local Bishop Sutton / Yeo Valley daily weather data (Open-Meteo).
"""

import os
from datetime import date, timedelta
from typing import Callable, Dict, Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

import habitat_config

WEATHER_CSV_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "data",
    "bishop_sutton_weather_daily.csv",
)


@st.cache_data(ttl=300)
def load_weather_csv(csv_path: str = WEATHER_CSV_PATH) -> pd.DataFrame:
    """Loads the Bishop Sutton daily weather CSV."""
    if not os.path.exists(csv_path):
        return pd.DataFrame()
    df = pd.read_csv(csv_path)
    if df.empty or "date" not in df.columns:
        return pd.DataFrame()
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    df = df.sort_values("date").drop_duplicates(subset=["date"], keep="last").reset_index(drop=True)
    return df


@st.cache_data(ttl=300)
def fetch_detections_range(
    _query_api,
    bucket: str,
    start_date_str: str,
    end_date_str: str,
) -> pd.DataFrame:
    """
    Fetches InfluxDB detection records across [start_date_str, end_date_str] (inclusive UTC).
    """
    start_iso = f"{start_date_str}T00:00:00Z"
    end_dt = date.fromisoformat(end_date_str) + timedelta(days=1)
    stop_iso = f"{end_dt.isoformat()}T00:00:00Z"

    flux_query = f'''
    from(bucket: "{bucket}")
      |> range(start: {start_iso}, stop: {stop_iso})
      |> filter(fn: (r) => r["_measurement"] == "acoupi_detections" or r["_measurement"] == "acoupi_data")
      |> filter(fn: (r) => r["_field"] == "c" or r["_field"] == "confidence" or r["_field"] == "confidence_score" or r["_field"] == "detection_score" or r["_field"] == "value" or r["_field"] == "s" or r["_field"] == "label" or r["_field"] == "species")
      |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
    '''
    try:
        df = _query_api.query_data_frame(flux_query)
        if isinstance(df, list):
            df = pd.concat(df, ignore_index=True) if len(df) > 0 else pd.DataFrame()
        return df
    except Exception as e:
        print(f"Error querying InfluxDB detections for Data Explorer: {e}")
        return pd.DataFrame()


def prepare_daily_device_matrix(
    raw_df: pd.DataFrame,
    all_dates: list,
    deployments: Dict,
    normalize_device_id: Callable[[str], str],
    is_deployed: Callable[[str, Dict], bool],
    resolve_species: Callable,
    natural_sort_key: Callable,
    device_scope: str = "Deployed Devices Only",
    habitat_filter: Optional[list] = None,
    taxa_filter: str = "All Species (Birds & Bats)",
    confidence_threshold: float = 0.50,
    hide_spotted_crake: bool = True,
) -> pd.DataFrame:
    """
    Normalizes raw InfluxDB detections and pivots them into a complete
    (Devices x Dates) daily count matrix.
    """
    if raw_df is None or raw_df.empty or "_time" not in raw_df.columns:
        return pd.DataFrame(columns=all_dates)

    df = raw_df.copy()
    df["Time"] = pd.to_datetime(df["_time"], utc=True)
    df["Date"] = df["Time"].dt.strftime("%Y-%m-%d")

    def _resolve_dev(row):
        dev = row.get("device_id")
        if pd.notna(dev) and str(dev).strip() and str(dev).strip().lower() not in ("nan", "none", "null", "unknown"):
            return normalize_device_id(str(dev).strip())
        topic = row.get("topic")
        if pd.notna(topic) and isinstance(topic, str):
            parts = topic.split("/")
            if len(parts) >= 3 and parts[0] == "yeo" and parts[1] == "acoupi":
                return normalize_device_id(parts[2])
            if len(parts) >= 2 and parts[0] == "yeo":
                return normalize_device_id(parts[1])
        return "unknown"

    df["Device"] = df.apply(_resolve_dev, axis=1)
    if device_scope == "Deployed Devices Only":
        df = df[df["Device"].apply(lambda d: is_deployed(d, deployments))]

    if df.empty:
        return pd.DataFrame(columns=all_dates)

    # Extract confidence
    conf_series = pd.Series(index=df.index, dtype="float64")
    for col in ["c", "confidence", "confidence_score", "detection_score"]:
        if col in df.columns:
            conf_series = conf_series.fillna(pd.to_numeric(df[col], errors="coerce"))
    df["Confidence"] = conf_series

    # Extract & resolve species
    species_raw = pd.Series(index=df.index, dtype="object")
    for col in ["s", "label", "species", "value"]:
        if col in df.columns:
            valid_vals = df[col].astype(str).replace({"nan": None, "None": None, "": None, "<NA>": None})
            species_raw = species_raw.fillna(valid_vals)

    resolved_meta = [resolve_species(v) for v in species_raw]
    df["Common_Name"] = [m["common_name"] for m in resolved_meta]
    df["Scientific_Name"] = [m["species"] for m in resolved_meta]
    df["Category"] = [m["category"] for m in resolved_meta]

    df = df.dropna(subset=["Confidence", "Common_Name"])
    df = df[df["Confidence"] >= confidence_threshold]

    if taxa_filter == "Birds Only":
        df = df[df["Category"] == "Bird"]
    elif taxa_filter == "Bats Only":
        df = df[df["Category"] == "Bat"]
    elif taxa_filter == "All Species (Birds & Bats)":
        df = df[df["Category"].isin(["Bird", "Bat"])]

    if hide_spotted_crake and not df.empty:
        crake_mask = (
            (df["Common_Name"].str.lower() == "spotted crake")
            | (df["Scientific_Name"].str.lower() == "porzana porzana")
        )
        df = df[~crake_mask]

    if df.empty:
        return pd.DataFrame(columns=all_dates)

    def _friendly(dev_id: str) -> str:
        if dev_id in deployments and deployments[dev_id].get("name"):
            return deployments[dev_id]["name"]
        return dev_id

    df["Device_Friendly"] = df["Device"].apply(_friendly)
    if habitat_filter:
        allowed_habs = set(habitat_filter)
        df = df[df["Device_Friendly"].apply(lambda n: habitat_config.get_habitat(n) in allowed_habs)]

    if df.empty:
        return pd.DataFrame(columns=all_dates)

    counts = df.groupby(["Device_Friendly", "Date"]).size().unstack(fill_value=0)
    counts = counts.reindex(columns=all_dates, fill_value=0)

    # Group devices alongside each other by Habitat / Site (1 -> 15)
    sorted_devs = sorted(counts.index.tolist(), key=habitat_config.habitat_sort_key)
    counts = counts.reindex(index=sorted_devs)
    return counts


def build_detections_weather_figure(
    counts_df: pd.DataFrame,
    weather_df: pd.DataFrame,
    all_dates: list,
    use_log_scale: bool = True,
    weather_window: str = "24-Hour Daily",
    show_min_max_bands: bool = True,
) -> go.Figure:
    """
    Builds a vertically aligned Plotly figure sharing the daily X-axis:
      Row 1: Daily detections per device (Heatmap)
      Row 2: Temperature (°C) line graph (with optional min–max shaded band)
      Row 3: Relative Humidity (%) line graph (with optional min–max shaded band)
      Row 4: Wind Speed (m/s) line graph (with optional max wind line)
      Row 5: Rainfall (mm) line graph with subtle area fill
    """
    w = weather_df.set_index("date").reindex(all_dates) if not weather_df.empty else pd.DataFrame(index=all_dates)
    is_night = (weather_window == "Nocturnal (Dusk–Dawn)")

    n_devices = max(1, len(counts_df.index))
    det_weight = max(3.6, min(6.5, n_devices * 0.55))
    row_weights = [det_weight, 1.45, 1.35, 1.35, 1.35]
    total_w = sum(row_weights)
    row_heights = [rw / total_w for rw in row_weights]
    vertical_spacing = 0.042

    prefix = "Nocturnal" if is_night else "Daily"
    fig = make_subplots(
        rows=5,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=vertical_spacing,
        row_heights=row_heights,
        subplot_titles=[
            "Daily Detections per Device",
            f"{prefix} Temperature (°C)",
            f"{prefix} Relative Humidity (%)",
            f"{prefix} Wind Speed (m/s)",
            f"{prefix} Rainfall (mm)",
        ],
    )

    det_dom = fig.layout.yaxis.domain

    # --- ROW 1: Daily Detections per Device (Heatmap, grouped by Habitat) ---
    if not counts_df.empty:
        # Reverse row order so Site 1 (Dairy pasture) appears at the top of the heatmap
        ordered_devs = list(reversed(counts_df.index.tolist()))
        y_labels = [habitat_config.format_device_with_habitat(d) for d in ordered_devs]
        raw_matrix = counts_df.loc[ordered_devs, all_dates].to_numpy(dtype=float)
        if use_log_scale:
            z_det = np.log10(raw_matrix + 1.0)
            max_raw = float(np.nanmax(raw_matrix)) if raw_matrix.size else 0.0
            tick_candidates = [0, 1, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000]
            tick_raw = [t for t in tick_candidates if t <= max(10.0, max_raw * 1.15)]
            if len(tick_raw) > 6:
                tick_raw = [t for t in [0, 1, 10, 100, 1000, 10000] if t <= max(10.0, max_raw * 1.5)]
            cb_det = dict(
                title="Detections",
                y=(float(det_dom[0]) + float(det_dom[1])) / 2.0,
                len=max(0.14, (float(det_dom[1]) - float(det_dom[0])) * 0.94),
                thickness=13,
                tickvals=[np.log10(t + 1.0) for t in tick_raw],
                ticktext=[f"{t:,}" for t in tick_raw],
            )
        else:
            z_det = raw_matrix
            cb_det = dict(
                title="Detections",
                y=(float(det_dom[0]) + float(det_dom[1])) / 2.0,
                len=max(0.14, (float(det_dom[1]) - float(det_dom[0])) * 0.94),
                thickness=13,
            )

        # Build rich hover text including Site # and Habitat
        hover_matrix = []
        for r_i, dev_name in enumerate(ordered_devs):
            info = habitat_config.get_site_info(dev_name)
            site_txt = f"Site {info['site']} · {info['habitat']}" if info else "Unassigned"
            row_txt = [
                f"<b>{dev_name}</b> ({site_txt})<br>Date: {d}<br>Detections: <b>{int(raw_matrix[r_i, c_i]):,}</b>"
                for c_i, d in enumerate(all_dates)
            ]
            hover_matrix.append(row_txt)

        fig.add_trace(
            go.Heatmap(
                z=z_det,
                x=all_dates,
                y=y_labels,
                text=hover_matrix,
                colorscale="Viridis",
                colorbar=cb_det,
                xgap=1,
                ygap=2,
                showlegend=False,
                hovertemplate="%{text}<extra></extra>",
            ),
            row=1,
            col=1,
        )

        # Add subtle divider lines between distinct Habitat zones on Row 1
        row_habitats = [habitat_config.get_habitat(d) for d in ordered_devs]
        for idx in range(len(row_habitats) - 1):
            if row_habitats[idx] != row_habitats[idx + 1]:
                fig.add_hline(
                    y=idx + 0.5,
                    line_color="#ffffff",
                    line_width=2.0,
                    row=1,
                    col=1,
                )
    else:
        fig.add_trace(
            go.Heatmap(
                z=[[0] * len(all_dates)],
                x=all_dates,
                y=["No detections"],
                colorscale="Viridis",
                showscale=False,
                showlegend=False,
                hovertemplate="Date: %{x}<br>Detections: 0<extra></extra>",
            ),
            row=1,
            col=1,
        )

    def _col_vals(col_name: str) -> np.ndarray:
        if col_name in w.columns:
            return pd.to_numeric(w[col_name], errors="coerce").to_numpy(dtype=float)
        return np.full(len(all_dates), np.nan, dtype=float)

    marker_size = 5 if len(all_dates) <= 45 else 3

    # --- ROW 2: Temperature (°C) Line Graph ---
    temp_mean = _col_vals("night_temp_mean_c" if is_night else "temp_mean_c")
    temp_min = _col_vals("night_temp_min_c" if is_night else "temp_min_c")
    temp_max = _col_vals("temp_max_c")

    if show_min_max_bands and not is_night:
        fig.add_trace(
            go.Scatter(
                x=all_dates,
                y=temp_max,
                mode="lines",
                line=dict(width=0),
                showlegend=False,
                hovertemplate="Temp Max: %{y:.1f} °C<extra></extra>",
            ),
            row=2,
            col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=all_dates,
                y=temp_min,
                mode="lines",
                line=dict(width=0),
                fill="tonexty",
                fillcolor="rgba(234, 88, 12, 0.16)",
                name="Temp Min–Max",
                showlegend=False,
                hovertemplate="Temp Min: %{y:.1f} °C<extra></extra>",
            ),
            row=2,
            col=1,
        )
    elif show_min_max_bands and is_night:
        fig.add_trace(
            go.Scatter(
                x=all_dates,
                y=temp_min,
                mode="lines",
                line=dict(color="rgba(234, 88, 12, 0.45)", width=1.4, dash="dot"),
                showlegend=False,
                hovertemplate="Night Min: %{y:.1f} °C<extra></extra>",
            ),
            row=2,
            col=1,
        )

    fig.add_trace(
        go.Scatter(
            x=all_dates,
            y=temp_mean,
            mode="lines+markers",
            line=dict(color="#ea580c", width=2.2),
            marker=dict(size=marker_size, color="#ea580c"),
            name="Temp Mean",
            showlegend=False,
            hovertemplate="<b>Temp Mean: %{y:.1f} °C</b><extra></extra>",
        ),
        row=2,
        col=1,
    )

    # --- ROW 3: Relative Humidity (%) Line Graph ---
    hum_mean = _col_vals("night_humidity_mean_pct" if is_night else "humidity_mean_pct")
    hum_min = _col_vals("humidity_min_pct")
    hum_max = _col_vals("humidity_max_pct")

    if show_min_max_bands and not is_night:
        fig.add_trace(
            go.Scatter(
                x=all_dates,
                y=hum_max,
                mode="lines",
                line=dict(width=0),
                showlegend=False,
                hovertemplate="RH Max: %{y:.0f}%<extra></extra>",
            ),
            row=3,
            col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=all_dates,
                y=hum_min,
                mode="lines",
                line=dict(width=0),
                fill="tonexty",
                fillcolor="rgba(13, 148, 136, 0.16)",
                showlegend=False,
                hovertemplate="RH Min: %{y:.0f}%<extra></extra>",
            ),
            row=3,
            col=1,
        )

    fig.add_trace(
        go.Scatter(
            x=all_dates,
            y=hum_mean,
            mode="lines+markers",
            line=dict(color="#0d9488", width=2.2),
            marker=dict(size=marker_size, color="#0d9488"),
            name="Humidity Mean",
            showlegend=False,
            hovertemplate="<b>RH Mean: %{y:.0f}%</b><extra></extra>",
        ),
        row=3,
        col=1,
    )

    # --- ROW 4: Wind Speed (m/s) Line Graph ---
    wind_mean = _col_vals("night_wind_mean_mps" if is_night else "wind_mean_mps")
    wind_min = _col_vals("wind_min_mps")
    wind_max = _col_vals("night_wind_max_mps" if is_night else "wind_max_mps")

    if show_min_max_bands:
        if not is_night:
            fig.add_trace(
                go.Scatter(
                    x=all_dates,
                    y=wind_max,
                    mode="lines",
                    line=dict(width=0),
                    showlegend=False,
                    hovertemplate="Wind Max: %{y:.1f} m/s<extra></extra>",
                ),
                row=4,
                col=1,
            )
            fig.add_trace(
                go.Scatter(
                    x=all_dates,
                    y=wind_min,
                    mode="lines",
                    line=dict(width=0),
                    fill="tonexty",
                    fillcolor="rgba(124, 58, 237, 0.14)",
                    showlegend=False,
                    hovertemplate="Wind Min: %{y:.1f} m/s<extra></extra>",
                ),
                row=4,
                col=1,
            )
        else:
            fig.add_trace(
                go.Scatter(
                    x=all_dates,
                    y=wind_max,
                    mode="lines",
                    line=dict(color="rgba(124, 58, 237, 0.45)", width=1.4, dash="dot"),
                    showlegend=False,
                    hovertemplate="Night Max Wind: %{y:.1f} m/s<extra></extra>",
                ),
                row=4,
                col=1,
            )

    fig.add_trace(
        go.Scatter(
            x=all_dates,
            y=wind_mean,
            mode="lines+markers",
            line=dict(color="#7c3aed", width=2.2),
            marker=dict(size=marker_size, color="#7c3aed"),
            name="Wind Mean",
            showlegend=False,
            hovertemplate="<b>Wind Mean: %{y:.1f} m/s</b><extra></extra>",
        ),
        row=4,
        col=1,
    )

    # --- ROW 5: Rainfall (mm) Line Graph with Area Fill ---
    rain_vals = _col_vals("night_rain_mm" if is_night else "rain_mm")
    fig.add_trace(
        go.Scatter(
            x=all_dates,
            y=rain_vals,
            mode="lines+markers",
            line=dict(color="#2563eb", width=2.2),
            marker=dict(size=marker_size, color="#2563eb"),
            fill="tozeroy",
            fillcolor="rgba(37, 99, 235, 0.18)",
            name="Rainfall",
            showlegend=False,
            hovertemplate="<b>Rain: %{y:.1f} mm</b><extra></extra>",
        ),
        row=5,
        col=1,
    )

    total_height = int(max(760, min(1100, 500 + n_devices * 32)))
    fig.update_layout(
        height=total_height,
        template="plotly_white",
        margin=dict(l=215, r=85, t=40, b=52),
        hovermode="x",
        hoverlabel=dict(bgcolor="#0f172a", font_color="#f8fafc"),
    )

    for ann in fig.layout.annotations:
        ann.font.size = 12
        ann.x = 0.0
        ann.xanchor = "left"

    # Vertical guide spike across all aligned rows for easy visual comparison
    fig.update_xaxes(
        showspikes=True,
        spikemode="across",
        spikesnap="cursor",
        spikecolor="#94a3b8",
        spikethickness=1,
        spikedash="dot",
    )
    fig.update_xaxes(
        title_text="Date (Days)",
        row=5,
        col=1,
        tickangle=-30,
        showgrid=False,
    )

    fig.update_yaxes(showgrid=False, row=1, col=1)
    fig.update_yaxes(title_text="°C", row=2, col=1, gridcolor="#e2e8f0")
    fig.update_yaxes(title_text="%", row=3, col=1, range=[0, 105], gridcolor="#e2e8f0")
    fig.update_yaxes(title_text="m/s", row=4, col=1, rangemode="tozero", gridcolor="#e2e8f0")
    fig.update_yaxes(title_text="mm", row=5, col=1, rangemode="tozero", gridcolor="#e2e8f0")

    return fig


def render_data_explorer(
    query_api,
    bucket: str,
    deployments: Dict,
    normalize_device_id: Callable[[str], str],
    is_deployed: Callable[[str, Dict], bool],
    resolve_species: Callable,
    natural_sort_key: Callable,
):
    """Renders the Data Explorer page with daily detections heatmap & aligned weather line charts."""
    st.markdown("## Data Explorer — Bioacoustics & Local Weather")
    st.caption(
        "Compare daily acoustic detection patterns across monitoring nodes alongside daily "
        "temperature, humidity, wind speed, and rainfall for Bishop Sutton / Yeo Valley."
    )

    weather_df = load_weather_csv()

    # --- SIDEBAR CONTROLS ---
    st.sidebar.markdown("### Data Explorer Controls")

    today = date.today()
    if not weather_df.empty:
        w_min = date.fromisoformat(weather_df["date"].iloc[0])
        w_max = date.fromisoformat(weather_df["date"].iloc[-1])
    else:
        w_min = today - timedelta(days=90)
        w_max = today - timedelta(days=1)

    range_preset = st.sidebar.selectbox(
        "Date Range:",
        options=[
            "Last 30 Days",
            "Last 60 Days",
            "Last 90 Days",
            "All Weather Dates",
            "Custom Range",
        ],
        index=0,
        key="data_exp_range_preset",
    )

    if range_preset == "Last 30 Days":
        start_d = max(w_min, w_max - timedelta(days=29))
        end_d = w_max
    elif range_preset == "Last 60 Days":
        start_d = max(w_min, w_max - timedelta(days=59))
        end_d = w_max
    elif range_preset == "Last 90 Days":
        start_d = max(w_min, w_max - timedelta(days=89))
        end_d = w_max
    elif range_preset == "All Weather Dates":
        start_d, end_d = w_min, w_max
    else:
        c_start = st.sidebar.date_input("Start Date:", value=max(w_min, w_max - timedelta(days=29)), min_value=w_min, max_value=today)
        c_end = st.sidebar.date_input("End Date:", value=w_max, min_value=c_start, max_value=today)
        start_d, end_d = c_start, c_end

    device_scope = st.sidebar.radio(
        "Device Scope:",
        options=["Deployed Devices Only", "All Devices"],
        index=0,
        key="data_exp_device_scope",
    )

    selected_habitats = st.sidebar.multiselect(
        "Habitat Zones:",
        options=habitat_config.HABITAT_ORDER,
        default=[],
        key="data_exp_habitats",
        help="Filter to one or more habitat zones (leave empty to show all).",
    )

    taxa_filter = st.sidebar.selectbox(
        "Taxa / Category Filter:",
        options=["All Species (Birds & Bats)", "Birds Only", "Bats Only", "All Detections (incl. Other)"],
        index=0,
        key="data_exp_taxa",
    )

    confidence_threshold = st.sidebar.slider(
        "Min Confidence Threshold:",
        min_value=0.0,
        max_value=1.0,
        value=0.50,
        step=0.05,
        key="data_exp_conf",
    )

    hide_spotted_crake = st.sidebar.toggle(
        "Hide Spotted Crake (ID 238)",
        value=True,
        key="data_exp_hide_crake",
    )

    st.sidebar.markdown("---")
    st.sidebar.markdown("### Weather Options")

    weather_window = st.sidebar.radio(
        "Weather Aggregation Window:",
        options=["24-Hour Daily", "Nocturnal (Dusk–Dawn)"],
        index=1 if taxa_filter == "Bats Only" else 0,
        help="Use 24-Hour Daily for birds / general overview, or Nocturnal (sunset → sunrise) for bat activity.",
    )

    show_min_max_bands = st.sidebar.toggle(
        "Show Daily Min–Max Range",
        value=True,
        help="Display shaded daily min–max envelopes behind mean temperature, humidity, and wind speed lines.",
    )

    use_log_scale = st.sidebar.toggle(
        "Log₁₀ Detection Color Scale",
        value=True,
        help="Recommended when one active night has hundreds/thousands of detections so quieter nodes stay legible.",
    )

    if st.sidebar.button("Refresh Weather CSV", use_container_width=True):
        try:
            import fetch_weather

            with st.spinner("Updating Bishop Sutton weather CSV..."):
                rc = fetch_weather.main(["--start", w_min.isoformat(), "--out", WEATHER_CSV_PATH])
            if rc == 0:
                load_weather_csv.clear()
                st.sidebar.success("Weather CSV updated!")
                st.rerun()
            else:
                st.sidebar.error("Weather refresh returned an error.")
        except Exception as e:
            st.sidebar.error(f"Could not refresh weather: {e}")

    if weather_df.empty:
        st.warning(
            "Weather CSV (`data/bishop_sutton_weather_daily.csv`) was not found. "
            "Run `python3 fetch_weather.py` or click **Refresh Weather CSV** in the sidebar."
        )

    all_dates = []
    cur = start_d
    while cur <= end_d:
        all_dates.append(cur.isoformat())
        cur += timedelta(days=1)

    with st.spinner(f"Loading daily detections ({start_d} → {end_d})..."):
        raw_df = fetch_detections_range(query_api, bucket, start_d.isoformat(), end_d.isoformat())

    counts_df = prepare_daily_device_matrix(
        raw_df=raw_df,
        all_dates=all_dates,
        deployments=deployments,
        normalize_device_id=normalize_device_id,
        is_deployed=is_deployed,
        resolve_species=resolve_species,
        natural_sort_key=natural_sort_key,
        device_scope=device_scope,
        habitat_filter=selected_habitats or None,
        taxa_filter=taxa_filter,
        confidence_threshold=confidence_threshold,
        hide_spotted_crake=hide_spotted_crake,
    )

    w_slice = weather_df[weather_df["date"].isin(all_dates)] if not weather_df.empty else pd.DataFrame()

    # --- KPI METRICS ROW ---
    total_dets = int(counts_df.to_numpy().sum()) if not counts_df.empty else 0
    active_nodes = len(counts_df.index) if not counts_df.empty else 0
    temp_col = "night_temp_mean_c" if weather_window == "Nocturnal (Dusk–Dawn)" else "temp_mean_c"
    rain_col = "night_rain_mm" if weather_window == "Nocturnal (Dusk–Dawn)" else "rain_mm"

    avg_temp_str = (
        f"{pd.to_numeric(w_slice[temp_col], errors='coerce').mean():.1f} °C"
        if (not w_slice.empty and temp_col in w_slice.columns and w_slice[temp_col].notna().any())
        else "N/A"
    )
    total_rain_str = (
        f"{pd.to_numeric(w_slice[rain_col], errors='coerce').sum():.1f} mm"
        if (not w_slice.empty and rain_col in w_slice.columns and w_slice[rain_col].notna().any())
        else "N/A"
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Detections (Filtered)", f"{total_dets:,}")
    k2.metric("Reporting Devices", f"{active_nodes}")
    k3.metric("Days Shown", f"{len(all_dates)}")
    k4.metric("Avg Temp" + (" (Night)" if "Nocturnal" in weather_window else ""), avg_temp_str)
    k5.metric("Total Rain" + (" (Night)" if "Nocturnal" in weather_window else ""), total_rain_str)

    st.markdown("---")

    # --- PANEL 1: DAILY DETECTIONS HEATMAP & ALIGNED WEATHER LINE GRAPHS ---
    with st.container(border=True):
        st.markdown("### Panel 1 · Daily Detections per Device & Weather Trends")
        st.caption(
            f"Showing **{start_d}** → **{end_d}** ({len(all_dates)} days) · "
            f"**{taxa_filter}** (Confidence ≥ {confidence_threshold:.2f}) · "
            f"Weather window: **{weather_window}**"
        )

        fig = build_detections_weather_figure(
            counts_df=counts_df,
            weather_df=weather_df,
            all_dates=all_dates,
            use_log_scale=use_log_scale,
            weather_window=weather_window,
            show_min_max_bands=show_min_max_bands,
        )
        st.plotly_chart(fig, use_container_width=True)

        if counts_df.empty:
            st.info(
                "No detections matched the current filters in this date window — "
                "try expanding the date range or lowering the confidence threshold."
            )

        if not w_slice.empty:
            with st.expander("View Daily Weather Data Table"):
                st.dataframe(w_slice, use_container_width=True, hide_index=True)

    # --- DATA ATTRIBUTION ---
    st.markdown("---")
    st.caption(
        "**Data Attribution:** "
        "Weather data provided by [Open-Meteo.com](https://open-meteo.com/) "
        "(ERA5 reanalysis & forecast data, CC BY 4.0) for Bishop Sutton / Yeo Valley (51.325°N, 2.675°W)."
    )
