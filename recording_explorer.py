"""
Recording & Spectrogram Explorer for Yeo Acoupi
Provides an interactive gallery to browse spectrograms, listen to corresponding audio,
and view matched machine learning classification telemetry from InfluxDB.
"""

import math
from collections import defaultdict
from datetime import datetime, timezone
import pandas as pd
import streamlit as st

import s3_service
import metadata_correlator
import spectrogram_service
import habitat_config


@st.dialog("Full Spectrogram", width="large")
def _show_spectrogram_dialog(title: str, png_bytes: bytes, download_filename: str, caption: str):
    """Modal zoom viewer for on-demand generated spectrograms."""
    st.markdown(f"**{title}**")
    st.image(png_bytes, caption=caption, width="stretch")
    st.download_button(
        "Download Full PNG",
        data=png_bytes,
        file_name=download_filename,
        mime="image/png",
        key=f"dialog_dl_{download_filename}",
    )


def get_species_group(common_name: str, scientific_name: str, taxa: str) -> str:
    """Classifies a species into a higher-level ecological type / guild / family."""
    if not common_name or common_name == "Uncorrelated Detection":
        return "Uncorrelated / Unclassified"

    c = common_name.lower()
    s = scientific_name.lower() if scientific_name else ""

    if taxa.lower() == "bat":
        if "pipistrelle" in c or "pipistrellus" in s:
            return "Pipistrelles (Pipistrellus)"
        if "myotis" in s or any(x in c for x in ["daubenton", "natterer", "whiskered", "brandt", "alcathoe", "bechstein"]):
            return "Myotis Bats"
        if any(x in c for x in ["noctule", "leisler", "serotine"]):
            return "Big Bats (Nyctalus / Serotine)"
        if "horseshoe" in c or "rhinolophus" in s:
            return "Horseshoe Bats (Rhinolophus)"
        if "long-eared" in c or "plecotus" in s:
            return "Long-eared Bats (Plecotus)"
        if "barbastelle" in c or "barbastella" in s:
            return "Barbastelle"
        return "Other Bats"
    else:
        if any(x in c for x in ["warbler", "chiffchaff", "blackcap", "whitethroat"]):
            return "Warblers"
        if "tit" in c:
            return "Tits"
        if any(x in c for x in ["finch", "linnet", "redpoll", "siskin", "bunting"]):
            return "Finches & Buntings"
        if any(x in c for x in ["thrush", "blackbird", "fieldfare", "redwing"]):
            return "Thrushes"
        if any(x in c for x in ["sparrowhawk", "buzzard", "kestrel", "owl", "falcon", "kite", "hawk"]):
            return "Raptors & Owls"
        if any(x in c for x in ["duck", "goose", "swan", "crake", "moorhen", "coot", "grebe", "teal", "mallard"]):
            return "Waterfowl & Rails"
        if any(x in c for x in ["pigeon", "dove"]):
            return "Pigeons & Doves"
        if any(x in c for x in ["crow", "magpie", "jay", "rook", "jackdaw", "raven"]):
            return "Corvids"
        if any(x in c for x in ["woodpecker"]):
            return "Woodpeckers"
        return "Other Birds"


def _build_species_group_summary(recordings: list) -> pd.DataFrame:
    """Builds a summary DataFrame grouped by species type across all recordings."""
    buckets = defaultdict(list)
    for r in recordings:
        buckets[r["species_group"]].append(r)

    rows = []
    for group_name, items in buckets.items():
        confs = [x["confidence"] for x in items if x.get("confidence") is not None]
        dates = sorted({x["date_str"] for x in items if x.get("date_str") and x["date_str"] != "Unknown Date"})
        species_set = {
            x["common_name"]
            for x in items
            if x.get("matched") and x.get("common_name") and x["common_name"] != "Uncorrelated Detection"
        }
        date_span = f"{dates[0]} → {dates[-1]}" if len(dates) > 1 else (dates[0] if dates else "—")
        rows.append({
            "Species Type": group_name,
            "Recordings": len(items),
            "Species": len(species_set),
            "Days Active": len(dates),
            "Avg Confidence": f"{sum(confs) / len(confs):.1%}" if confs else "N/A",
            "Date Range": date_span,
            "_is_uncorr": 1 if group_name == "Uncorrelated / Unclassified" else 0,
        })

    rows.sort(key=lambda r: (r["_is_uncorr"], -r["Recordings"], r["Species Type"]))
    for r in rows:
        del r["_is_uncorr"]
    return pd.DataFrame(rows)


def _render_recording_card(
    item: dict,
    spec_info: dict,
    is_bat: bool,
    speed_float: float,
    show_date_in_header: bool,
    card_key_suffix: str,
):
    """Renders a single recording card inside the active Streamlit column."""
    with st.container(border=True):
        # 1. Header with Time (or Date + Time) & Telemetry Status
        time_label = (
            item.get("datetime_display") or item["time_display"]
            if show_date_in_header
            else item["time_display"]
        )

        if item["matched"]:
            conf = item.get("confidence") or 0.0
            conf_pct = item.get("confidence_pct", f"{conf * 100:.1f}%")
            if conf >= 0.8:
                badge_color = "#10b981"  # Emerald green
                conf_label = "High"
            elif conf >= 0.5:
                badge_color = "#f59e0b"  # Amber
                conf_label = "Med"
            else:
                badge_color = "#ef4444"  # Red
                conf_label = "Low"

            st.markdown(
                f"<div style='display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;'>"
                f"  <span style='font-size: 0.9rem; font-weight: 600;'>{time_label}</span>"
                f"  <span style='background: {badge_color}22; color: {badge_color}; border: 1px solid {badge_color}; border-radius: 12px; padding: 2px 8px; font-size: 0.75rem; font-weight: 600;'>{conf_pct} · {conf_label}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"<div style='display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;'>"
                f"  <span style='font-size: 0.9rem; font-weight: 600;'>{time_label}</span>"
                f"  <span style='background: #64748b22; color: #64748b; border: 1px solid #64748b; border-radius: 12px; padding: 2px 8px; font-size: 0.75rem;'>No Influx Record</span>"
                f"</div>",
                unsafe_allow_html=True,
            )

        # 2. Spectrogram Image (On-Demand Generated & Cached PNG)
        png_bytes = spec_info.get("bytes")
        if png_bytes:
            st.image(
                png_bytes,
                caption=f"{item['filename']}",
                width="stretch",
            )
        else:
            st.warning(
                f"Could not render spectrogram: {spec_info.get('error', 'Unavailable')}"
            )

        # 3. Species Classification Pill with Species Group Tag
        if item["matched"]:
            sp_group = item.get("species_group", "")
            st.markdown(
                f"<div style='background: #f8fafc; dark:background: #1e293b; padding: 8px; border-radius: 8px; margin-bottom: 8px;'>"
                f"  <div style='display: flex; justify-content: space-between; align-items: baseline;'>"
                f"    <span style='font-size: 1.02rem; font-weight: bold;'>{item['common_name']}</span>"
                f"    <span style='font-size: 0.72rem; color: #64748b; background: #e2e8f0; border-radius: 4px; padding: 1px 5px;'>{sp_group}</span>"
                f"  </div>"
                f"  <div style='font-size: 0.8rem; color: #64748b; font-style: italic; margin-top: 2px;'>{item['scientific_name']}</div>"
                f"  <div style='font-size: 0.85rem; margin-top: 4px;'>Score: <b>{item['confidence_pct']}</b></div>"
                f"</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"<div style='background: #f8fafc; padding: 8px; border-radius: 8px; margin-bottom: 8px;'>"
                f"  <div style='font-size: 0.95rem; color: #64748b;'><i>Audio captured — no paired telemetry</i></div>"
                f"</div>",
                unsafe_allow_html=True,
            )

        # 4. Audio Player
        audio_url = item.get("audio_url") or s3_service.get_audio_url(item["wav_key"])
        if is_bat:
            loaded_set = st.session_state.setdefault("loaded_bat_audio", set())
            audio_token = (item["wav_key"], speed_float)
            if audio_token in loaded_set:
                try:
                    expanded_wav = spectrogram_service.get_time_expanded_wav(
                        item["wav_key"],
                        playback_rate=speed_float,
                        etag=item.get("etag", ""),
                    )
                    should_autoplay = st.session_state.get("autoplay_bat_token") == audio_token
                    if should_autoplay:
                        st.session_state["autoplay_bat_token"] = None
                    st.audio(expanded_wav, format="audio/wav", autoplay=should_autoplay)
                except Exception as e:
                    st.error(f"Audio load failed: {e}")
            else:
                if st.button(
                    f"Play Bat Audio ({speed_float}x)",
                    key=f"play_bat_{card_key_suffix}",
                    use_container_width=True,
                ):
                    loaded_set.add(audio_token)
                    st.session_state["autoplay_bat_token"] = audio_token
                    st.rerun()
        else:
            st.audio(audio_url, format="audio/wav")

        # 5. Direct Links / Actions for Audio and Spectrogram
        if png_bytes:
            png_filename = f"{item.get('stem') or item['filename'].rsplit('.', 1)[0]}.png"
            col_link1, col_link2, col_link3 = st.columns([1.15, 0.95, 0.95])
            with col_link1:
                st.markdown(f"[WAV File]({audio_url})")
            with col_link2:
                if st.button("Zoom", key=f"zoom_{card_key_suffix}", use_container_width=True):
                    dlg_title = f"{item['common_name']} · {time_label}" if item["matched"] else time_label
                    _show_spectrogram_dialog(dlg_title, png_bytes, png_filename, item["filename"])
            with col_link3:
                st.download_button(
                    "PNG",
                    data=png_bytes,
                    file_name=png_filename,
                    mime="image/png",
                    key=f"dl_{card_key_suffix}",
                    use_container_width=True,
                )
        else:
            st.markdown(f"[WAV File]({audio_url})")


def _render_cards_grid(
    items: list,
    page_spectrograms: dict,
    is_bat: bool,
    speed_float: float,
    show_date_in_header: bool,
    key_prefix: str,
    cols_per_row: int = 3,
):
    """Renders a list of recording items in a responsive 3-column grid."""
    for row_start in range(0, len(items), cols_per_row):
        row_items = items[row_start : row_start + cols_per_row]
        cols = st.columns(cols_per_row)
        for idx, item in enumerate(row_items):
            spec_info = page_spectrograms.get(item["wav_key"], {})
            with cols[idx]:
                _render_recording_card(
                    item=item,
                    spec_info=spec_info,
                    is_bat=is_bat,
                    speed_float=speed_float,
                    show_date_in_header=show_date_in_header,
                    card_key_suffix=f"{key_prefix}_{row_start + idx}",
                )


def render_recording_explorer(deployments=None):
    """Renders the main Recording & Spectrogram Explorer page."""
    total_bucket_recordings = s3_service.count_bucket_recordings()
    if total_bucket_recordings is not None:
        st.markdown(f"## Bioacoustic Recording & Spectrogram Explorer ({total_bucket_recordings:,} recordings)")
    else:
        st.markdown("## Bioacoustic Recording & Spectrogram Explorer")
    st.caption(
        "Browse edge-captured spectrograms, listen to synced audio recordings, and audit "
        "machine learning classifications (**BatDetect2** & **BirdNET**) against central InfluxDB telemetry."
    )

    # --- SIDEBAR CONTROLS ---
    st.sidebar.markdown("### Explorer Controls")

    # 1. Device Selection
    available_s3_folders = s3_service.list_available_s3_devices()
    if not available_s3_folders:
        st.warning("No recording folders detected in the S3 bucket.")
        return

    # Build friendly device names with Habitat, grouped alongside each other by Habitat/Site
    sorted_folders = sorted(
        available_s3_folders,
        key=lambda f: habitat_config.habitat_sort_key(
            s3_service.get_friendly_device_name(f, deployments=deployments)
        ),
    )
    device_options = {}
    for folder in sorted_folders:
        friendly = s3_service.get_friendly_device_name(folder, deployments=deployments)
        hab_label = habitat_config.format_device_with_habitat(friendly)
        disp = f"{hab_label} ({folder})" if friendly != folder else hab_label
        device_options[disp] = folder

    selected_disp = st.sidebar.selectbox(
        "Select Device Node:",
        options=list(device_options.keys()),
        index=0,
        help="Select which Acoupi monitoring node to explore.",
    )
    selected_s3_folder = device_options[selected_disp]

    # 2. Taxa Category Selection
    taxa_option = st.sidebar.radio(
        "Taxa Category:",
        options=["Bats (BatDetect2)", "Birds (BirdNET)"],
        index=0,
        help="Switch between ultrasonic bat recordings and acoustic bird recordings.",
    )
    taxa_key = "bat" if "bat" in taxa_option.lower() else "bird"
    is_bat = (taxa_key == "bat")

    # 3. Browse Mode: By Date vs By Species Type (All Dates)
    browse_mode = st.sidebar.radio(
        "Browse Recordings By:",
        options=["By Date", "By Species Type (All Dates)"],
        index=0,
        help="Inspect a single recording day, or browse all dates on this device grouped by species type.",
    )
    is_species_mode = ("Species Type" in browse_mode)

    # 4. Date Selection (By Date mode only)
    selected_date = None
    if not is_species_mode:
        available_dates = s3_service.list_available_dates(selected_s3_folder, taxa_key)
        if not available_dates:
            st.info(f"No {taxa_key} recordings found for **{selected_disp}** in the S3 bucket.")
            return

        selected_date = st.sidebar.selectbox(
            "Select Recording Date:",
            options=available_dates,
            index=0,
            help="Dates with recordings available in the bucket.",
        )

    # 5. Bat Ultrasonic Playback Speed Setting
    speed_float = 0.1
    if is_bat:
        playback_speed = st.sidebar.select_slider(
            "Bat Playback Rate:",
            options=[
                "0.05x (20x slower)",
                "0.1x (10x slower - Audible)",
                "0.25x (4x slower)",
                "0.5x (2x slower)",
            ],
            value="0.1x (10x slower - Audible)",
            help="Bat calls are ultrasonic (>20kHz). Time-expansion shifts ultrasound down into human hearing range.",
        )
        if "0.05x" in playback_speed:
            speed_float = 0.05
        elif "0.1x" in playback_speed:
            speed_float = 0.1
        elif "0.25x" in playback_speed:
            speed_float = 0.25
        elif "0.5x" in playback_speed:
            speed_float = 0.5

    # --- FETCH & CORRELATE DATA ---
    if is_species_mode:
        with st.spinner(f"Loading & correlating all {taxa_key} recordings for {selected_disp}..."):
            raw_recordings = s3_service.list_all_recordings_for_device(selected_s3_folder, taxa_key)
            enriched_recordings = metadata_correlator.correlate_recordings_for_device(
                raw_recordings,
                selected_s3_folder,
                tolerance_seconds=4,
                deployments=deployments,
            )
        if not enriched_recordings:
            st.info(f"No {taxa_key} recordings found for **{selected_disp}** in the S3 bucket.")
            return
    else:
        with st.spinner(f"Loading recordings for {selected_date}..."):
            raw_recordings = s3_service.list_recordings_for_day(selected_s3_folder, taxa_key, selected_date)
            enriched_recordings = metadata_correlator.correlate_recordings_with_detections(
                raw_recordings,
                selected_s3_folder,
                selected_date,
                tolerance_seconds=4,
                deployments=deployments,
            )
        if not enriched_recordings:
            st.warning(f"No recordings found for {selected_disp} on {selected_date}.")
            return

    # Attach species type / group to each recording
    for r in enriched_recordings:
        r["species_group"] = get_species_group(
            r.get("common_name", ""),
            r.get("scientific_name", ""),
            taxa_key.capitalize(),
        )

    # --- FILTERS IN SIDEBAR ---
    st.sidebar.markdown("---")
    st.sidebar.markdown("### Filters & Sorting")

    # 1. Species Group / Type Filter (with counts!)
    group_counts = defaultdict(int)
    for r in enriched_recordings:
        group_counts[r["species_group"]] += 1

    named_groups = sorted(
        [g for g in group_counts if g != "Uncorrelated / Unclassified"],
        key=lambda g: (-group_counts[g], g) if is_species_mode else (0, g),
    )
    ordered_groups = list(named_groups)
    if "Uncorrelated / Unclassified" in group_counts:
        ordered_groups.append("Uncorrelated / Unclassified")

    group_label_map = {f"All Species Types ({len(enriched_recordings):,})": "All Species Types"}
    for g in ordered_groups:
        group_label_map[f"{g} ({group_counts[g]:,})"] = g

    selected_group_label = st.sidebar.selectbox(
        "Species Type / Group:",
        options=list(group_label_map.keys()),
        index=0,
        help="Filter by ecological group (e.g. Pipistrelles, Myotis, Warblers, Finches).",
    )
    selected_group = group_label_map[selected_group_label]

    # Optional date subset filter when browsing across all dates
    selected_dates_filter = []
    if is_species_mode:
        all_rec_dates = sorted(
            {r["date_str"] for r in enriched_recordings if r.get("date_str") and r["date_str"] != "Unknown Date"},
            reverse=True,
        )
        if len(all_rec_dates) > 1:
            selected_dates_filter = st.sidebar.multiselect(
                "Filter Specific Dates (optional):",
                options=all_rec_dates,
                default=[],
                help="Leave empty to include all available dates.",
            )

    # 2. Specific Species Multiselect Filter with Counts (scoped to selected group)
    species_counts = {}
    for r in enriched_recordings:
        if selected_group != "All Species Types" and r["species_group"] != selected_group:
            continue
        name = r.get("common_name")
        if name and name != "Uncorrelated Detection":
            species_counts[name] = species_counts.get(name, 0) + 1

    species_display_map = {}
    for sp_name, count in sorted(species_counts.items(), key=lambda x: -x[1]):
        label = f"{sp_name} ({count})"
        species_display_map[label] = sp_name

    selected_species_labels = st.sidebar.multiselect(
        "Filter Specific Species:",
        options=list(species_display_map.keys()),
        default=[],
        help="Choose one or more specific species to isolate (leave empty to show all).",
    )
    selected_species_names = [species_display_map[lbl] for lbl in selected_species_labels]

    # 3. Minimum Confidence Threshold
    min_confidence = st.sidebar.slider(
        "Min Confidence Threshold:",
        min_value=0.0,
        max_value=1.0,
        value=0.0,
        step=0.05,
        format="%.2f",
        help="Filter out detections below this model confidence score.",
    )

    # 4. Telemetry Match Status Filter
    match_filter = st.sidebar.radio(
        "Classification Status:",
        options=["All Recordings", "Matched Telemetry Only", "Uncorrelated Audio Only"],
        index=0,
    )

    # 5. Sort By Option
    sort_options = [
        "Time: Latest First (Newest → Oldest)" if is_species_mode else "Time: Earliest First (00:00 → 23:59)",
        "Time: Earliest First (Oldest → Newest)" if is_species_mode else "Time: Latest First (23:59 → 00:00)",
        "Confidence: Highest First (100% → 0%)",
        "Confidence: Lowest First (0% → 100%)",
        "Species Name: A → Z",
        "Species Name: Z → A",
    ]
    sort_option = st.sidebar.selectbox(
        "Sort Within Group By:" if is_species_mode else "Sort Recordings By:",
        options=sort_options,
        index=0,
    )

    # --- APPLY FILTERS ---
    filtered_recordings = []
    date_filter_set = set(selected_dates_filter)
    for r in enriched_recordings:
        if selected_group != "All Species Types" and r["species_group"] != selected_group:
            continue
        if date_filter_set and r.get("date_str") not in date_filter_set:
            continue
        if selected_species_names and r["common_name"] not in selected_species_names:
            continue
        if min_confidence > 0:
            if r["confidence"] is None or r["confidence"] < min_confidence:
                continue
        if match_filter == "Matched Telemetry Only" and not r["matched"]:
            continue
        if match_filter == "Uncorrelated Audio Only" and r["matched"]:
            continue

        filtered_recordings.append(r)

    # --- APPLY SORTING ---
    min_dt = datetime.min.replace(tzinfo=timezone.utc)
    if "Earliest First" in sort_option:
        filtered_recordings.sort(key=lambda r: r.get("timestamp") or min_dt)
    elif "Latest First" in sort_option:
        filtered_recordings.sort(key=lambda r: r.get("timestamp") or min_dt, reverse=True)
    elif "Confidence: Highest First" in sort_option:
        filtered_recordings.sort(
            key=lambda r: (r["confidence"] if r.get("confidence") is not None else -1.0, r.get("timestamp") or min_dt),
            reverse=True,
        )
    elif "Confidence: Lowest First" in sort_option:
        filtered_recordings.sort(
            key=lambda r: (r["confidence"] if r.get("confidence") is not None else 999.0, r.get("timestamp") or min_dt)
        )
    elif "Species Name: A → Z" in sort_option:
        filtered_recordings.sort(key=lambda r: (r.get("common_name", "zzz"), r.get("timestamp") or min_dt))
    elif "Species Name: Z → A" in sort_option:
        filtered_recordings.sort(key=lambda r: (r.get("common_name", ""), r.get("timestamp") or min_dt), reverse=True)

    # In Species Type mode, keep recordings grouped together by species_group
    # (largest matched groups first, Uncorrelated last, preserving inner sort order).
    if is_species_mode:
        group_rank = {g: idx for idx, g in enumerate(ordered_groups)}
        filtered_recordings.sort(key=lambda r: group_rank.get(r["species_group"], 999))

    # --- SUMMARY KPI METRICS ---
    total_recs = len(enriched_recordings)
    matched_count = sum(1 for r in enriched_recordings if r["matched"])
    match_pct = (matched_count / total_recs * 100) if total_recs > 0 else 0

    matched_species_list = [
        r["common_name"]
        for r in enriched_recordings
        if r["matched"] and r["common_name"] != "Uncorrelated Detection"
    ]
    top_species = pd.Series(matched_species_list).mode().iloc[0] if matched_species_list else "None"

    conf_values = [r["confidence"] for r in enriched_recordings if r.get("confidence") is not None]
    avg_conf = f"{sum(conf_values) / len(conf_values):.1%}" if conf_values else "N/A"

    m1, m2, m3, m4, m5 = st.columns(5)
    if is_species_mode:
        distinct_days = len({r["date_str"] for r in enriched_recordings if r.get("date_str") and r["date_str"] != "Unknown Date"})
        m1.metric(f"Total Recordings ({distinct_days}d)", f"{total_recs:,}")
    else:
        m1.metric("Day Recordings", f"{total_recs:,}")
    m2.metric("Telemetry Matched", f"{matched_count:,} ({match_pct:.0f}%)")
    m3.metric("Species Detected", f"{len(set(matched_species_list))}")
    m4.metric("Top Species", top_species)
    m5.metric("Avg Confidence", avg_conf)

    # --- SPECIES TYPE BREAKDOWN TABLE (By Species Type mode) ---
    if is_species_mode:
        summary_df = _build_species_group_summary(enriched_recordings)
        with st.expander(f"Species Type Breakdown across {selected_disp} ({len(summary_df)} groups)", expanded=True):
            st.dataframe(summary_df, use_container_width=True, hide_index=True)

    st.markdown("---")

    # --- PAGINATION & VIEW CONTROLS ---
    items_per_page = 12
    total_filtered = len(filtered_recordings)

    if total_filtered == 0:
        st.info("No recordings match your current filters. Try resetting the species type, clearing the species multiselect, or lowering the confidence slider.")
        return

    total_pages = max(1, math.ceil(total_filtered / items_per_page))
    if st.session_state.get("rec_explorer_page", 1) > total_pages:
        st.session_state["rec_explorer_page"] = 1

    col_nav1, col_nav2 = st.columns([3, 2])
    with col_nav1:
        mode_note = f"Grouped by Species Type · {selected_group}" if is_species_mode else f"Date: {selected_date}"
        st.markdown(
            f"**Showing {total_filtered:,} of {total_recs:,} recordings** · {mode_note} · Sorted by: *{sort_option.split('(')[0].strip()}*"
        )
    with col_nav2:
        current_page = st.number_input(
            f"Page (1 to {total_pages}):",
            min_value=1,
            max_value=total_pages,
            value=1,
            step=1,
            key="rec_explorer_page",
        )

    start_idx = (current_page - 1) * items_per_page
    end_idx = min(start_idx + items_per_page, total_filtered)
    page_items = filtered_recordings[start_idx:end_idx]

    # --- RESOLVE SPECTROGRAMS FOR CURRENT PAGE IN PARALLEL ---
    if spectrogram_service.is_page_cached(page_items, taxa=taxa_key):
        page_spectrograms = spectrogram_service.resolve_page_spectrograms(
            page_items, taxa=taxa_key
        )
    else:
        with st.spinner("Generating spectrograms for current page..."):
            page_spectrograms = spectrogram_service.resolve_page_spectrograms(
                page_items, taxa=taxa_key
            )

    # --- RECORDING GALLERY GRID (3 Columns) ---
    st.markdown(f"#### Gallery — Page {current_page} of {total_pages}")

    if is_species_mode:
        # Render grouped sections on the active page with Species Type headers
        page_groups = defaultdict(list)
        for item in page_items:
            page_groups[item["species_group"]].append(item)

        filtered_group_totals = defaultdict(int)
        for r in filtered_recordings:
            filtered_group_totals[r["species_group"]] += 1

        for g_idx, (group_name, group_items) in enumerate(page_groups.items()):
            total_in_group = filtered_group_totals[group_name]
            st.markdown(f"##### {group_name} ({total_in_group:,} matching)")
            _render_cards_grid(
                items=group_items,
                page_spectrograms=page_spectrograms,
                is_bat=is_bat,
                speed_float=speed_float,
                show_date_in_header=True,
                key_prefix=f"p{current_page}_g{g_idx}_{start_idx}",
            )
    else:
        _render_cards_grid(
            items=page_items,
            page_spectrograms=page_spectrograms,
            is_bat=is_bat,
            speed_float=speed_float,
            show_date_in_header=False,
            key_prefix=f"p{current_page}_{start_idx}",
        )

    st.markdown("---")
    st.caption("Bioacoustic Spectrogram & Audio Explorer · Powered by Silo S3, InfluxDB, & Streamlit")
