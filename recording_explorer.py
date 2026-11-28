"""
Recording & Spectrogram Explorer for Yeo Acoupi
Provides an interactive gallery to browse spectrograms, listen to corresponding audio,
and view matched machine learning classification telemetry from InfluxDB.
"""

import json
import math
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
from datetime import datetime, timezone

import s3_service
import metadata_correlator
import spectrogram_service


@st.dialog("🔍 Full Spectrogram", width="large")
def _show_spectrogram_dialog(title: str, png_bytes: bytes, download_filename: str, caption: str):
    """Modal zoom viewer for on-demand generated spectrograms."""
    st.markdown(f"**{title}**")
    st.image(png_bytes, caption=caption, width="stretch")
    st.download_button(
        "⬇️ Download Full PNG",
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

def render_bat_audio_player(audio_url: str, default_rate: float = 0.1):
    """
    Renders a Web Audio API player for ultrasonic bat audio (e.g. 192 kHz / 256 kHz).
    Parses PCM WAV bytes directly into a 24 kHz virtual AudioBuffer rather than calling
    AudioContext.decodeAudioData() — avoiding browser sample-rate limits (>96/192 kHz)
    and preventing 48 kHz anti-aliasing resampling from destroying ultrasonic calls.
    """
    audio_url_js = json.dumps(audio_url)
    html_code = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <style>
      body {{
        margin: 0;
        padding: 0;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        color: #1e293b;
        background: transparent;
      }}
      .player-box {{
        background: #f1f5f9;
        border: 1px solid #cbd5e1;
        border-radius: 8px;
        padding: 6px 10px;
        box-sizing: border-box;
      }}
      .controls-row {{
        display: flex;
        align-items: center;
        gap: 8px;
      }}
      .play-btn {{
        background: #0284c7;
        color: white;
        border: none;
        border-radius: 6px;
        padding: 5px 12px;
        font-size: 0.8rem;
        font-weight: 600;
        cursor: pointer;
        display: flex;
        align-items: center;
        gap: 4px;
        flex-shrink: 0;
        transition: background 0.15s ease;
      }}
      .play-btn:hover {{
        background: #0369a1;
      }}
      .play-btn:disabled {{
        opacity: 0.65;
        cursor: wait;
      }}
      .time-text {{
        font-size: 0.72rem;
        color: #475569;
        font-variant-numeric: tabular-nums;
        min-width: 70px;
        text-align: right;
        flex-shrink: 0;
      }}
      .seek-bar {{
        flex-grow: 1;
        cursor: pointer;
        accent-color: #0284c7;
        height: 6px;
      }}
      .speed-row {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        margin-top: 5px;
        padding-top: 4px;
        border-top: 1px dashed #cbd5e1;
        font-size: 0.72rem;
        color: #64748b;
        gap: 6px;
      }}
      .speed-btn-group {{
        display: flex;
        gap: 4px;
        flex-shrink: 0;
      }}
      .speed-btn {{
        background: #ffffff;
        border: 1px solid #cbd5e1;
        border-radius: 4px;
        padding: 1px 6px;
        font-size: 0.68rem;
        cursor: pointer;
        color: #334155;
        transition: all 0.15s ease;
      }}
      .speed-btn.active {{
        background: #0284c7;
        color: #ffffff;
        border-color: #0284c7;
        font-weight: 600;
      }}
      .status-badge {{
        font-size: 0.7rem;
        color: #0369a1;
        font-weight: 500;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
      }}
      .status-badge.error {{
        color: #dc2626;
      }}
    </style>
    </head>
    <body>
    <div class="player-box">
      <div class="controls-row">
        <button id="playBtn" class="play-btn" onclick="togglePlay()">
          <span id="playIcon">▶</span> <span id="playLabel">Play</span>
        </button>
        <input type="range" id="seekBar" class="seek-bar" value="0" min="0" max="100" step="0.1" oninput="onSeekInput()" onchange="onSeekChange()">
        <span id="timeDisplay" class="time-text">0:00 / --:--</span>
      </div>
      <div class="speed-row">
        <span class="status-badge" id="statusBadge">🦇 10x Slower (Audible)</span>
        <div class="speed-btn-group">
          <button class="speed-btn {'active' if default_rate == 0.1 else ''}" id="btn-0.1" onclick="setSpeed(0.1)">0.1x (Audible)</button>
          <button class="speed-btn {'active' if default_rate == 0.25 else ''}" id="btn-0.25" onclick="setSpeed(0.25)">0.25x</button>
          <button class="speed-btn {'active' if default_rate == 0.5 else ''}" id="btn-0.5" onclick="setSpeed(0.5)">0.5x</button>
          <button class="speed-btn {'active' if default_rate == 1.0 else ''}" id="btn-1.0" onclick="setSpeed(1.0)">1.0x</button>
        </div>
      </div>
    </div>

    <script>
      let audioCtx = null;
      let audioBuffer = null;
      let virtualScale = 1.0;
      let currentSource = null;
      let isPlaying = false;
      let startCtxTime = 0;
      let offsetBufferTime = 0;
      let currentRate = {default_rate};
      let isSeeking = false;
      let animId = null;
      const audioUrl = {audio_url_js};

      function getAudioContext() {{
        if (!audioCtx) {{
          audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        }}
        if (audioCtx.state === 'suspended') {{
          audioCtx.resume();
        }}
        return audioCtx;
      }}

      function getEffectiveRate(rate = currentRate) {{
        return rate * virtualScale;
      }}

      function readAscii(view, offset, len) {{
        let s = "";
        for (let i = 0; i < len; i++) {{
          s += String.fromCharCode(view.getUint8(offset + i));
        }}
        return s;
      }}

      function decodeUltrasonicWav(ctx, arrayBuf) {{
        const view = new DataView(arrayBuf);
        if (view.byteLength < 44) return null;
        if (readAscii(view, 0, 4) !== "RIFF" || readAscii(view, 8, 4) !== "WAVE") {{
          return null;
        }}

        let audioFormat = 0;
        let numChannels = 0;
        let sampleRate = 0;
        let bitsPerSample = 0;
        let dataOffset = -1;
        let dataSize = 0;

        let offset = 12;
        while (offset + 8 <= view.byteLength) {{
          const chunkId = readAscii(view, offset, 4);
          const chunkSize = view.getUint32(offset + 4, true);
          const bodyOffset = offset + 8;

          if (chunkId === "fmt " && bodyOffset + 16 <= view.byteLength) {{
            audioFormat = view.getUint16(bodyOffset, true);
            numChannels = view.getUint16(bodyOffset + 2, true);
            sampleRate = view.getUint32(bodyOffset + 4, true);
            bitsPerSample = view.getUint16(bodyOffset + 14, true);
            if (audioFormat === 0xFFFE && chunkSize >= 40 && bodyOffset + 26 <= view.byteLength) {{
              audioFormat = view.getUint16(bodyOffset + 24, true);
            }}
          }} else if (chunkId === "data") {{
            dataOffset = bodyOffset;
            dataSize = Math.min(chunkSize, view.byteLength - bodyOffset);
            break;
          }}

          offset = bodyOffset + chunkSize + (chunkSize & 1);
        }}

        if (dataOffset < 0 || !sampleRate || !numChannels || !bitsPerSample) {{
          return null;
        }}
        if (audioFormat !== 1 && audioFormat !== 3) {{
          return null;
        }}

        const bytesPerSample = bitsPerSample / 8;
        const frameBytes = bytesPerSample * numChannels;
        const numFrames = Math.floor(dataSize / frameBytes);
        if (numFrames <= 0) return null;

        // Map ultrasonic sample rates (>48 kHz) into a 24 kHz virtual AudioBuffer
        // so all browsers accept 192/256/384 kHz WAVs without downsampling away ultrasound.
        let scale = 1.0;
        let bufferSR = sampleRate;
        if (sampleRate > 48000) {{
          bufferSR = 24000;
          scale = sampleRate / bufferSR;
        }} else if (sampleRate < 8000) {{
          bufferSR = 24000;
          scale = sampleRate / bufferSR;
        }}

        const buffer = ctx.createBuffer(numChannels, numFrames, bufferSR);
        for (let ch = 0; ch < numChannels; ch++) {{
          const out = buffer.getChannelData(ch);
          let pos = dataOffset + ch * bytesPerSample;
          if (audioFormat === 1 && bitsPerSample === 16) {{
            for (let i = 0; i < numFrames; i++, pos += frameBytes) {{
              out[i] = view.getInt16(pos, true) / 32768.0;
            }}
          }} else if (audioFormat === 1 && bitsPerSample === 8) {{
            for (let i = 0; i < numFrames; i++, pos += frameBytes) {{
              out[i] = (view.getUint8(pos) - 128) / 128.0;
            }}
          }} else if (audioFormat === 1 && bitsPerSample === 24) {{
            for (let i = 0; i < numFrames; i++, pos += frameBytes) {{
              let v = view.getUint8(pos) | (view.getUint8(pos + 1) << 8) | (view.getUint8(pos + 2) << 16);
              if (v & 0x800000) v -= 0x1000000;
              out[i] = v / 8388608.0;
            }}
          }} else if (audioFormat === 1 && bitsPerSample === 32) {{
            for (let i = 0; i < numFrames; i++, pos += frameBytes) {{
              out[i] = view.getInt32(pos, true) / 2147483648.0;
            }}
          }} else if (audioFormat === 3 && bitsPerSample === 32) {{
            for (let i = 0; i < numFrames; i++, pos += frameBytes) {{
              out[i] = view.getFloat32(pos, true);
            }}
          }} else {{
            return null;
          }}
        }}

        return {{ buffer, scale }};
      }}

      function formatTime(sec) {{
        if (isNaN(sec) || sec < 0) sec = 0;
        const m = Math.floor(sec / 60);
        const s = Math.floor(sec % 60);
        return m + ":" + (s < 10 ? "0" : "") + s;
      }}

      function setStatus(text, isError = false) {{
        const el = document.getElementById("statusBadge");
        el.textContent = text;
        el.title = text;
        if (isError) el.classList.add("error");
        else el.classList.remove("error");
      }}

      function updateSpeedBadge(rate) {{
        if (rate === 0.1) {{
          setStatus("🦇 10x Slower (Audible)");
        }} else if (rate === 1.0) {{
          setStatus("⚡ Real-time (Ultrasonic)");
        }} else {{
          setStatus((1 / rate).toFixed(1) + "x Slower");
        }}
      }}

      function updateUI() {{
        if (!audioBuffer) return;
        const effRate = getEffectiveRate();
        const bufDuration = audioBuffer.duration;
        const playDuration = bufDuration / effRate;

        if (isPlaying && !isSeeking) {{
          const elapsedCtx = audioCtx.currentTime - startCtxTime;
          const currentBufPos = offsetBufferTime + (elapsedCtx * effRate);

          if (currentBufPos >= bufDuration) {{
            stopPlayback(true);
            return;
          }}

          const currentPlayPos = currentBufPos / effRate;
          document.getElementById("seekBar").value = (currentBufPos / bufDuration) * 100;
          document.getElementById("timeDisplay").textContent = formatTime(currentPlayPos) + " / " + formatTime(playDuration);
        }}

        if (isPlaying) {{
          animId = requestAnimationFrame(updateUI);
        }}
      }}

      async function togglePlay() {{
        const ctx = getAudioContext();
        if (isPlaying) {{
          pausePlayback();
          return;
        }}

        if (!audioBuffer) {{
          document.getElementById("playLabel").textContent = "Loading...";
          document.getElementById("playBtn").disabled = true;
          try {{
            const resp = await fetch(audioUrl);
            if (!resp.ok) {{
              throw new Error("HTTP " + resp.status);
            }}
            const arrayBuf = await resp.arrayBuffer();
            const parsed = decodeUltrasonicWav(ctx, arrayBuf);
            if (parsed) {{
              audioBuffer = parsed.buffer;
              virtualScale = parsed.scale;
            }} else {{
              audioBuffer = await ctx.decodeAudioData(arrayBuf);
              virtualScale = 1.0;
            }}
            updateSpeedBadge(currentRate);
          }} catch (err) {{
            document.getElementById("playLabel").textContent = "Retry";
            const msg = (err && err.message) ? err.message : "Load failed";
            if (msg.toLowerCase().includes("fetch") || msg.toLowerCase().includes("network")) {{
              setStatus("CORS blocked — enable Server-side bat audio", true);
            }} else {{
              setStatus("Audio error: " + msg, true);
            }}
            document.getElementById("playBtn").disabled = false;
            return;
          }}
          document.getElementById("playBtn").disabled = false;
        }}

        startPlaybackAt(offsetBufferTime);
      }}

      function startPlaybackAt(bufOffset) {{
        const ctx = getAudioContext();
        if (currentSource) {{
          try {{ currentSource.stop(); }} catch (e) {{}}
        }}

        const effRate = getEffectiveRate();
        offsetBufferTime = Math.max(0, Math.min(bufOffset, audioBuffer.duration));
        currentSource = ctx.createBufferSource();
        currentSource.buffer = audioBuffer;
        currentSource.playbackRate.value = effRate;
        currentSource.connect(ctx.destination);

        startCtxTime = ctx.currentTime;
        currentSource.start(0, offsetBufferTime);
        isPlaying = true;

        document.getElementById("playIcon").textContent = "⏸";
        document.getElementById("playLabel").textContent = "Pause";

        cancelAnimationFrame(animId);
        animId = requestAnimationFrame(updateUI);
      }}

      function pausePlayback() {{
        if (!isPlaying) return;
        const ctx = getAudioContext();
        const effRate = getEffectiveRate();
        const elapsedCtx = ctx.currentTime - startCtxTime;
        offsetBufferTime = offsetBufferTime + (elapsedCtx * effRate);

        if (currentSource) {{
          try {{ currentSource.stop(); }} catch (e) {{}}
          currentSource = null;
        }}
        isPlaying = false;
        cancelAnimationFrame(animId);

        document.getElementById("playIcon").textContent = "▶";
        document.getElementById("playLabel").textContent = "Play";
      }}

      function stopPlayback(resetToStart = false) {{
        if (currentSource) {{
          try {{ currentSource.stop(); }} catch (e) {{}}
          currentSource = null;
        }}
        isPlaying = false;
        cancelAnimationFrame(animId);

        document.getElementById("playIcon").textContent = "▶";
        document.getElementById("playLabel").textContent = "Play";

        if (resetToStart) {{
          offsetBufferTime = 0;
          document.getElementById("seekBar").value = 0;
          if (audioBuffer) {{
            const playDuration = audioBuffer.duration / getEffectiveRate();
            document.getElementById("timeDisplay").textContent = "0:00 / " + formatTime(playDuration);
          }}
        }}
      }}

      function onSeekInput() {{
        isSeeking = true;
        if (audioBuffer) {{
          const effRate = getEffectiveRate();
          const pct = parseFloat(document.getElementById("seekBar").value) / 100;
          const targetBufPos = pct * audioBuffer.duration;
          const targetPlayPos = targetBufPos / effRate;
          const playDuration = audioBuffer.duration / effRate;
          document.getElementById("timeDisplay").textContent = formatTime(targetPlayPos) + " / " + formatTime(playDuration);
        }}
      }}

      function onSeekChange() {{
        isSeeking = false;
        if (audioBuffer) {{
          const pct = parseFloat(document.getElementById("seekBar").value) / 100;
          const targetBufPos = pct * audioBuffer.duration;
          if (isPlaying) {{
            startPlaybackAt(targetBufPos);
          }} else {{
            offsetBufferTime = targetBufPos;
          }}
        }}
      }}

      function setSpeed(rate) {{
        const prevEffRate = getEffectiveRate(currentRate);
        currentRate = rate;
        ['0.1', '0.25', '0.5', '1.0'].forEach(s => {{
          const btn = document.getElementById('btn-' + s);
          if (btn) btn.classList.remove('active');
        }});
        const activeBtn = document.getElementById('btn-' + rate.toString());
        if (activeBtn) activeBtn.classList.add('active');

        updateSpeedBadge(rate);

        if (isPlaying) {{
          const ctx = getAudioContext();
          const elapsedCtx = ctx.currentTime - startCtxTime;
          const currentBufPos = offsetBufferTime + (elapsedCtx * prevEffRate);
          startPlaybackAt(currentBufPos);
        }} else if (audioBuffer) {{
          const effRate = getEffectiveRate();
          const playDuration = audioBuffer.duration / effRate;
          const currentPlayPos = offsetBufferTime / effRate;
          document.getElementById("timeDisplay").textContent = formatTime(currentPlayPos) + " / " + formatTime(playDuration);
        }}
      }}

      updateSpeedBadge(currentRate);
    </script>
    </body>
    </html>
    """
    components.html(html_code, height=72)

def render_recording_explorer(deployments=None):
    """Renders the main Recording & Spectrogram Explorer page."""
    st.markdown("## 🎙️ Bioacoustic Recording & Spectrogram Explorer")
    st.caption(
        "Browse edge-captured spectrograms, listen to synced audio recordings, and audit "
        "machine learning classifications (**BatDetect2** & **BirdNET**) against central InfluxDB telemetry."
    )

    # --- SIDEBAR CONTROLS ---
    st.sidebar.markdown("### 🎛️ Explorer Controls")

    # 1. Device Selection
    available_s3_folders = s3_service.list_available_s3_devices()
    if not available_s3_folders:
        st.warning("No recording folders detected in the S3 bucket.")
        return

    # Build friendly device names for display
    device_options = {}
    for folder in available_s3_folders:
        friendly = s3_service.get_friendly_device_name(folder, deployments=deployments)
        disp = f"{friendly} ({folder})" if friendly != folder else folder
        device_options[disp] = folder

    selected_disp = st.sidebar.selectbox(
        "Select Device Node:",
        options=list(device_options.keys()),
        index=0,
        help="Select which Acoupi monitoring node to explore."
    )
    selected_s3_folder = device_options[selected_disp]

    # 2. Taxa Category Selection
    taxa_option = st.sidebar.radio(
        "Taxa Category:",
        options=["🦇 Bats (BatDetect2)", "🐦 Birds (BirdNET)"],
        index=0,
        help="Switch between ultrasonic bat recordings and acoustic bird recordings."
    )
    taxa_key = "bat" if "bat" in taxa_option.lower() else "bird"

    # 3. Date Selection
    available_dates = s3_service.list_available_dates(selected_s3_folder, taxa_key)
    if not available_dates:
        st.info(f"No {taxa_key} recordings found for **{selected_disp}** in the S3 bucket.")
        return

    selected_date = st.sidebar.selectbox(
        "Select Recording Date:",
        options=available_dates,
        index=0,
        help="Dates with recordings available in the bucket."
    )

    # 4. Bat Ultrasonic Playback Speed Setting
    is_bat = (taxa_key == "bat")
    playback_speed = "0.1x (10x slower - Audible)"
    speed_float = 0.1
    server_audio_mode = False
    if is_bat:
        playback_speed = st.sidebar.select_slider(
            "Default Bat Playback Rate:",
            options=["0.1x (10x slower - Audible)", "0.25x (4x slower)", "0.5x (2x slower)", "1.0x (Real-time)"],
            value="0.1x (10x slower - Audible)",
            help="Bat calls are ultrasonic (>20kHz). Slowing down audio time-expands high frequencies into the human hearing range."
        )
        if "0.1x" in playback_speed:
            speed_float = 0.1
        elif "0.25x" in playback_speed:
            speed_float = 0.25
        elif "0.5x" in playback_speed:
            speed_float = 0.5
        elif "1.0x" in playback_speed:
            speed_float = 1.0
        server_audio_mode = st.sidebar.checkbox(
            "Server-side bat audio (CORS fallback)",
            value=False,
            help="Enable if browser playback is blocked by MinIO CORS. Time-expands WAV audio on the server and plays via native HTML5 audio.",
        )

    # --- FETCH & CORRELATE DATA ---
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
            taxa_key.capitalize()
        )

    # --- FILTERS IN SIDEBAR ---
    st.sidebar.markdown("---")
    st.sidebar.markdown("### 🔍 Filters & Sorting")

    # 1. Species Group / Type Filter
    available_groups = sorted(list(set(r["species_group"] for r in enriched_recordings)))
    group_options = ["All Species Types"] + [g for g in available_groups if g != "Uncorrelated / Unclassified"]
    if "Uncorrelated / Unclassified" in available_groups:
        group_options.append("Uncorrelated / Unclassified")

    selected_group = st.sidebar.selectbox(
        "Species Type / Group:",
        options=group_options,
        index=0,
        help="Filter by ecological group (e.g. Pipistrelles, Myotis, Warblers, Finches)."
    )

    # 2. Specific Species Multiselect Filter with Counts
    species_counts = {}
    for r in enriched_recordings:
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
        help="Choose one or more specific species to isolate (leave empty to show all)."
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
        help="Filter out detections below this model confidence score."
    )

    # 4. Telemetry Match Status Filter
    match_filter = st.sidebar.radio(
        "Classification Status:",
        options=["All Recordings", "Matched Telemetry Only", "Uncorrelated Audio Only"],
        index=0
    )

    # 5. Sort By Option
    sort_option = st.sidebar.selectbox(
        "Sort Recordings By:",
        options=[
            "🕒 Time: Earliest First (00:00 → 23:59)",
            "🕒 Time: Latest First (23:59 → 00:00)",
            "🎯 Confidence: Highest First (100% → 0%)",
            "🎯 Confidence: Lowest First (0% → 100%)",
            "🔤 Species Name: A → Z",
            "🔤 Species Name: Z → A",
        ],
        index=0
    )

    # --- APPLY FILTERS ---
    filtered_recordings = []
    for r in enriched_recordings:
        # Group filter
        if selected_group != "All Species Types" and r["species_group"] != selected_group:
            continue
        # Specific species multiselect filter
        if selected_species_names and r["common_name"] not in selected_species_names:
            continue
        # Confidence filter
        if min_confidence > 0:
            if r["confidence"] is None or r["confidence"] < min_confidence:
                continue
        # Match status filter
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
        filtered_recordings.sort(key=lambda r: (r["confidence"] if r.get("confidence") is not None else -1.0, r.get("timestamp") or min_dt), reverse=True)
    elif "Confidence: Lowest First" in sort_option:
        filtered_recordings.sort(key=lambda r: (r["confidence"] if r.get("confidence") is not None else 999.0, r.get("timestamp") or min_dt))
    elif "Species Name: A → Z" in sort_option:
        filtered_recordings.sort(key=lambda r: (r.get("common_name", "zzz"), r.get("timestamp") or min_dt))
    elif "Species Name: Z → A" in sort_option:
        filtered_recordings.sort(key=lambda r: (r.get("common_name", ""), r.get("timestamp") or min_dt), reverse=True)

    # --- SUMMARY KPI METRICS ---
    total_recs = len(enriched_recordings)
    matched_count = sum(1 for r in enriched_recordings if r["matched"])
    match_pct = (matched_count / total_recs * 100) if total_recs > 0 else 0

    matched_species_list = [r["common_name"] for r in enriched_recordings if r["matched"] and r["common_name"] != "Uncorrelated Detection"]
    top_species = pd.Series(matched_species_list).mode().iloc[0] if matched_species_list else "None"

    conf_values = [r["confidence"] for r in enriched_recordings if r.get("confidence") is not None]
    avg_conf = f"{sum(conf_values) / len(conf_values):.1%}" if conf_values else "N/A"

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Day Recordings", f"{total_recs:,}")
    m2.metric("Telemetry Matched", f"{matched_count:,} ({match_pct:.0f}%)")
    m3.metric("Species Detected", f"{len(set(matched_species_list))}")
    m4.metric("Top Species", top_species)
    m5.metric("Avg Confidence", avg_conf)

    st.markdown("---")

    # --- PAGINATION & VIEW CONTROLS ---
    items_per_page = 12
    total_filtered = len(filtered_recordings)

    if total_filtered == 0:
        st.info("No recordings match your current filters. Try resetting the species type, clearing the species multiselect, or lowering the confidence slider.")
        return

    total_pages = max(1, math.ceil(total_filtered / items_per_page))

    col_nav1, col_nav2 = st.columns([3, 2])
    with col_nav1:
        st.markdown(f"**Showing {total_filtered} of {total_recs} recordings** · Sorted by: *{sort_option.split('(')[0].strip()}*")
    with col_nav2:
        current_page = st.number_input(
            f"Page (1 to {total_pages}):",
            min_value=1,
            max_value=total_pages,
            value=1,
            step=1,
            key="rec_explorer_page"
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
    st.markdown(f"#### 🖼️ Gallery — Page {current_page} of {total_pages}")
    cols_per_row = 3

    for row_start in range(0, len(page_items), cols_per_row):
        row_items = page_items[row_start : row_start + cols_per_row]
        cols = st.columns(cols_per_row)

        for idx, item in enumerate(row_items):
            item_index = start_idx + row_start + idx
            spec_info = page_spectrograms.get(item["wav_key"], {})
            with cols[idx]:
                with st.container(border=True):
                    # 1. Header with Time & Telemetry Status
                    time_label = item["time_display"]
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
                            f"  <span style='font-size: 0.95rem; font-weight: 600;'>⏱️ {time_label}</span>"
                            f"  <span style='background: {badge_color}22; color: {badge_color}; border: 1px solid {badge_color}; border-radius: 12px; padding: 2px 8px; font-size: 0.75rem; font-weight: 600;'>{conf_pct} · {conf_label}</span>"
                            f"</div>",
                            unsafe_allow_html=True
                        )
                    else:
                        st.markdown(
                            f"<div style='display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;'>"
                            f"  <span style='font-size: 0.95rem; font-weight: 600;'>⏱️ {time_label}</span>"
                            f"  <span style='background: #64748b22; color: #64748b; border: 1px solid #64748b; border-radius: 12px; padding: 2px 8px; font-size: 0.75rem;'>No Influx Record</span>"
                            f"</div>",
                            unsafe_allow_html=True
                        )

                    # 2. Spectrogram Image (On-Demand Generated & Cached PNG)
                    png_bytes = spec_info.get("bytes")
                    if png_bytes:
                        st.image(
                            png_bytes,
                            caption=f"{item['filename']}",
                            width="stretch"
                        )
                    else:
                        st.warning(
                            f"Could not render spectrogram: {spec_info.get('error', 'Unavailable')}"
                        )

                    # 3. Species Classification Pill with Species Group Tag
                    if item["matched"]:
                        taxa_icon = "🦇" if item.get("category") == "Bat" else "🐦"
                        sp_group = item.get("species_group", "")
                        st.markdown(
                            f"<div style='background: #f8fafc; dark:background: #1e293b; padding: 8px; border-radius: 8px; margin-bottom: 8px;'>"
                            f"  <div style='display: flex; justify-content: space-between; align-items: baseline;'>"
                            f"    <span style='font-size: 1.02rem; font-weight: bold;'>{taxa_icon} {item['common_name']}</span>"
                            f"    <span style='font-size: 0.72rem; color: #64748b; background: #e2e8f0; border-radius: 4px; padding: 1px 5px;'>{sp_group}</span>"
                            f"  </div>"
                            f"  <div style='font-size: 0.8rem; color: #64748b; font-style: italic; margin-top: 2px;'>{item['scientific_name']}</div>"
                            f"  <div style='font-size: 0.85rem; margin-top: 4px;'>Score: <b>{item['confidence_pct']}</b></div>"
                            f"</div>",
                            unsafe_allow_html=True
                        )
                    else:
                        st.markdown(
                            f"<div style='background: #f8fafc; padding: 8px; border-radius: 8px; margin-bottom: 8px;'>"
                            f"  <div style='font-size: 0.95rem; color: #64748b;'><i>Audio captured — no paired telemetry</i></div>"
                            f"</div>",
                            unsafe_allow_html=True
                        )

                    # 4. Audio Player
                    audio_url = item["audio_url"]
                    if is_bat:
                        if server_audio_mode:
                            audio_cache_key = f"bat_srv_audio_{item['wav_key']}_{speed_float}"
                            if st.session_state.get(audio_cache_key):
                                st.audio(st.session_state[audio_cache_key], format="audio/wav")
                            else:
                                if st.button(
                                    f"🔊 Load Audio ({speed_float}x)",
                                    key=f"load_bat_{current_page}_{item_index}",
                                    use_container_width=True,
                                ):
                                    try:
                                        expanded = spectrogram_service.get_time_expanded_wav(
                                            item["wav_key"], playback_rate=speed_float
                                        )
                                        st.session_state[audio_cache_key] = expanded
                                        st.rerun()
                                    except Exception as e:
                                        st.error(f"Audio load failed: {e}")
                        else:
                            # Dedicated Web Audio API player with manual 256 kHz PCM WAV decoding
                            render_bat_audio_player(audio_url, default_rate=speed_float)
                    else:
                        st.audio(audio_url, format="audio/wav")

                    # 5. Direct Links / Actions for Audio and Spectrogram
                    if png_bytes:
                        png_filename = f"{item.get('stem') or item['filename'].rsplit('.', 1)[0]}.png"
                        col_link1, col_link2, col_link3 = st.columns([1.15, 0.95, 0.95])
                        with col_link1:
                            st.markdown(f"[📥 WAV File]({audio_url})")
                        with col_link2:
                            if st.button("🔍 Zoom", key=f"zoom_{current_page}_{item_index}", use_container_width=True):
                                dlg_title = f"{item['common_name']} · {time_label}" if item["matched"] else time_label
                                _show_spectrogram_dialog(dlg_title, png_bytes, png_filename, item["filename"])
                        with col_link3:
                            st.download_button(
                                "⬇️ PNG",
                                data=png_bytes,
                                file_name=png_filename,
                                mime="image/png",
                                key=f"dl_{current_page}_{item_index}",
                                use_container_width=True,
                            )
                    else:
                        st.markdown(f"[📥 WAV File]({audio_url})")

    st.markdown("---")
    st.caption("Bioacoustic Spectrogram & Audio Explorer · Powered by Silo S3, InfluxDB, & Streamlit")
