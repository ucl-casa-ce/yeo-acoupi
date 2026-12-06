/**
 * Interactive Ultrasonic Bat Player for Reveal.js
 * Rewrites the WAV sample-rate header in memory (true physical time expansion:
 * 256 kHz -> 25.6 kHz at 0.1x, 64 kHz at 0.25x) and plays via native HTML5 <audio>
 * so Safari, Chrome, and Firefox play ultrasonic bat calls reliably with zero
 * pitch-preservation loss and zero Web Audio API cross-sample-rate quirks.
 */
(function () {
  const CLIPS = {
    buzz: {
      label: "Clip A: Soprano pipistrelle feeding buzz (~55 kHz, 01:43 UTC)",
      wav: "media/batdetect2_20261128_014310_6a1136cb-2a84-4be0-a1ab-f27900dd62a4.wav",
      png: "media/batdetect2_20261128_014310_6a1136cb-2a84-4be0-a1ab-f27900dd62a4.png",
      peakKhz: 55,
      note: "256 kHz WAV — ~55 kHz calls accelerating into a terminal feeding buzz at 1.6–1.9 s"
    },
    pass: {
      label: "Clip B: Soprano pipistrelle pass (~55 kHz, 01:45 UTC)",
      wav: "media/batdetect2_20261128_014510_f7abcabc-d32b-4536-be55-94ab263dfb59.wav",
      png: "media/batdetect2_20261128_014510_f7abcabc-d32b-4536-be55-94ab263dfb59.png",
      peakKhz: 55,
      note: "256 kHz WAV — strong ~55 kHz search-phase pulses with 110 kHz harmonic"
    }
  };

  let currentKey = "buzz";
  let currentSpeed = 0.1; // 10x time expansion by default (audible!)
  let rawCache = {};      // key -> { arrayBuf, sampleRate, channels, bitsPerSample, dataOffset, dataSize, realDuration }
  let blobUrlCache = {};  // "key:speed" -> { url, duration }
  let audioEl = null;
  let isPlaying = false;
  let offsetSeconds = 0;  // clip time in real seconds (0 .. 3.0)
  let rafId = null;

  const els = {};

  function init() {
    els.playBtn = document.getElementById("bat-play-btn");
    els.resetBtn = document.getElementById("bat-reset-btn");
    els.clipSelect = document.getElementById("bat-clip-select");
    els.speedBtns = Array.from(document.querySelectorAll("[data-bat-speed]"));
    els.specImg = document.getElementById("bat-spec-img");
    els.stage = document.getElementById("bat-spec-stage");
    els.overlay = document.getElementById("bat-plot-overlay");
    els.playhead = document.getElementById("bat-playhead");
    els.status = document.getElementById("bat-status-text");
    els.freqReadout = document.getElementById("bat-freq-readout");
    els.timeReadout = document.getElementById("bat-time-readout");

    if (!els.playBtn || !els.specImg) return;

    if (els.clipSelect && CLIPS[els.clipSelect.value]) {
      currentKey = els.clipSelect.value;
    }

    audioEl = new Audio();
    audioEl.preload = "auto";
    audioEl.addEventListener("ended", () => {
      isPlaying = false;
      offsetSeconds = 0;
      els.playBtn.textContent = "Play Audio";
      cancelAnimationFrame(rafId);
      setPlayheadFraction(0);
      const raw = rawCache[currentKey];
      updateTimeReadout(0, raw ? raw.realDuration : 3.0);
    });
    audioEl.addEventListener("error", () => {
      isPlaying = false;
      els.playBtn.textContent = "Play Audio";
      const code = audioEl.error ? audioEl.error.code : "unknown";
      els.status.textContent = "Audio playback error (code " + code + ")";
      console.error("[bat-player] HTMLAudioElement error:", audioEl.error);
    });

    els.playBtn.addEventListener("click", togglePlay);
    els.resetBtn.addEventListener("click", () => {
      stopPlayback(true);
    });

    els.clipSelect.addEventListener("change", (e) => {
      stopPlayback(true);
      const nextKey = e.target.value;
      if (!CLIPS[nextKey]) return;
      currentKey = nextKey;
      const clip = CLIPS[currentKey];
      els.specImg.src = clip.png;
      els.status.textContent = clip.note;
      updateFreqReadout();
      preloadClip(currentKey);
    });

    els.speedBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const newSpeed = parseFloat(btn.getAttribute("data-bat-speed"));
        const wasPlaying = isPlaying;
        const resumeAt = getCurrentClipTime();
        if (wasPlaying) stopPlayback(false);
        currentSpeed = newSpeed;
        els.speedBtns.forEach((b) =>
          b.classList.toggle("active", parseFloat(b.getAttribute("data-bat-speed")) === currentSpeed)
        );
        updateFreqReadout();
        if (wasPlaying) {
          offsetSeconds = resumeAt;
          startPlayback();
        }
      });
    });

    // Click anywhere on spectrogram to seek
    els.stage.addEventListener("click", async (e) => {
      const rect = els.overlay.getBoundingClientRect();
      const rel = (e.clientX - rect.left) / rect.width;
      const clamped = Math.max(0, Math.min(0.99, rel));
      const raw = await loadRawWav(currentKey);
      if (!raw) return;
      const wasPlaying = isPlaying;
      if (wasPlaying) stopPlayback(false);
      offsetSeconds = clamped * raw.realDuration;
      setPlayheadFraction(clamped);
      updateTimeReadout(offsetSeconds, raw.realDuration);
      if (wasPlaying) {
        startPlayback();
      }
    });

    // Stop playback automatically when leaving the slide
    if (window.Reveal) {
      Reveal.on("slidechanged", () => {
        if (isPlaying) stopPlayback(false);
      });
    }

    updateFreqReadout();
    // Preload clips in the background so Play Audio runs synchronously on click (Safari-friendly)
    preloadClip(currentKey);
  }

  function preloadClip(key) {
    loadRawWav(key).then((raw) => {
      if (raw) {
        getSpeedBlob(key, 0.1);
        getSpeedBlob(key, 0.25);
        getSpeedBlob(key, 1.0);
      }
    });
  }

  function parseWavHeader(arrayBuf) {
    const view = new DataView(arrayBuf);
    if (view.byteLength < 44) return null;
    const str = (off, len) =>
      String.fromCharCode(...new Uint8Array(arrayBuf, off, len));
    if (str(0, 4) !== "RIFF" || str(8, 4) !== "WAVE") return null;

    let audioFormat = 1;
    let channels = 1;
    let sampleRate = 0;
    let bitsPerSample = 16;
    let dataOffset = -1;
    let dataSize = 0;

    let pos = 12;
    while (pos + 8 <= view.byteLength) {
      const id = str(pos, 4);
      const size = view.getUint32(pos + 4, true);
      if (id === "fmt ") {
        audioFormat = view.getUint16(pos + 8, true);
        channels = view.getUint16(pos + 10, true);
        sampleRate = view.getUint32(pos + 12, true);
        bitsPerSample = view.getUint16(pos + 22, true);
      } else if (id === "data") {
        dataOffset = pos + 8;
        dataSize = Math.min(size, view.byteLength - dataOffset);
        break;
      }
      pos += 8 + size + (size % 2);
    }

    if (audioFormat !== 1 || bitsPerSample !== 16 || !sampleRate || dataOffset < 0) {
      return null;
    }

    const bytesPerFrame = channels * 2;
    const numFrames = Math.floor(dataSize / bytesPerFrame);
    return {
      arrayBuf,
      channels,
      sampleRate,
      bitsPerSample,
      dataOffset,
      dataSize,
      numFrames,
      realDuration: numFrames / sampleRate
    };
  }

  function writeWavHeader(view, channels, sampleRate, dataBytes) {
    const writeStr = (off, s) => {
      for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i));
    };
    const blockAlign = channels * 2;
    writeStr(0, "RIFF");
    view.setUint32(4, 36 + dataBytes, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true); // PCM
    view.setUint16(22, channels, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * blockAlign, true);
    view.setUint16(32, blockAlign, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, dataBytes, true);
  }

  // Build a clean standard PCM WAV Blob for the requested time-expansion speed:
  // - 0.1x / 0.25x: keep every raw ultrasonic sample, rewrite header sampleRate to nativeRate * speed
  //   (e.g. 25,600 Hz or 64,000 Hz) with gentle 2x gain for crisp lecture-hall playback.
  // - 1.0x: downsample to 44.1 kHz real-time (strips >22 kHz ultrasound, authentic human hearing).
  function getSpeedBlob(key, speed) {
    const cacheKey = key + ":" + speed;
    if (blobUrlCache[cacheKey]) return blobUrlCache[cacheKey];

    const raw = rawCache[key];
    if (!raw) return null;

    const srcView = new DataView(raw.arrayBuf);
    const ch = raw.channels;

    if (speed >= 0.99) {
      const outRate = 44100;
      const outFrames = Math.max(1, Math.round(raw.realDuration * outRate));
      const dataBytes = outFrames * ch * 2;
      const outBuf = new ArrayBuffer(44 + dataBytes);
      const outView = new DataView(outBuf);
      writeWavHeader(outView, ch, outRate, dataBytes);

      const ratio = raw.numFrames / outFrames;
      for (let i = 0; i < outFrames; i++) {
        const start = Math.floor(i * ratio);
        const end = Math.min(raw.numFrames, Math.max(start + 1, Math.floor((i + 1) * ratio)));
        const count = end - start;
        for (let c = 0; c < ch; c++) {
          let sum = 0;
          for (let j = start; j < end; j++) {
            sum += srcView.getInt16(raw.dataOffset + (j * ch + c) * 2, true);
          }
          const avg = Math.round(sum / count);
          outView.setInt16(44 + (i * ch + c) * 2, Math.max(-32768, Math.min(32767, avg)), true);
        }
      }

      const blob = new Blob([outBuf], { type: "audio/wav" });
      const entry = { url: URL.createObjectURL(blob), duration: outFrames / outRate };
      blobUrlCache[cacheKey] = entry;
      return entry;
    }

    const outRate = Math.round(raw.sampleRate * speed);
    const dataBytes = raw.numFrames * ch * 2;
    const outBuf = new ArrayBuffer(44 + dataBytes);
    const outView = new DataView(outBuf);
    writeWavHeader(outView, ch, outRate, dataBytes);

    const gain = 2.0;
    const totalSamples = raw.numFrames * ch;
    for (let i = 0; i < totalSamples; i++) {
      const s = Math.round(srcView.getInt16(raw.dataOffset + i * 2, true) * gain);
      outView.setInt16(44 + i * 2, Math.max(-32768, Math.min(32767, s)), true);
    }

    const blob = new Blob([outBuf], { type: "audio/wav" });
    const entry = { url: URL.createObjectURL(blob), duration: raw.numFrames / outRate };
    blobUrlCache[cacheKey] = entry;
    return entry;
  }

  async function loadRawWav(key) {
    if (rawCache[key]) return rawCache[key];
    const clip = CLIPS[key];
    if (!clip) return null;
    els.status.textContent = "Loading ultrasonic WAV...";
    try {
      const res = await fetch(clip.wav);
      if (!res.ok) throw new Error("HTTP " + res.status);
      const arrayBuf = await res.arrayBuffer();
      const parsed = parseWavHeader(arrayBuf);
      if (!parsed) throw new Error("Unsupported WAV format");
      rawCache[key] = parsed;
      els.status.textContent = clip.note;
      return parsed;
    } catch (err) {
      const hint =
        window.location.protocol === "file:"
          ? "Audio load blocked on file:// (serve via: python3 -m http.server 8000)"
          : "Audio load error: " + (err && err.message ? err.message : String(err));
      els.status.textContent = hint;
      console.error("[bat-player] load error:", err);
      return null;
    }
  }

  function getCurrentClipTime() {
    const raw = rawCache[currentKey];
    if (!raw || !audioEl) return offsetSeconds;
    if (!isPlaying) return offsetSeconds;
    const blobEntry = blobUrlCache[currentKey + ":" + currentSpeed];
    const wallDur = blobEntry ? blobEntry.duration : raw.realDuration / currentSpeed;
    const frac = wallDur > 0 ? Math.min(1, audioEl.currentTime / wallDur) : 0;
    return frac * raw.realDuration;
  }

  function startPlayback() {
    const raw = rawCache[currentKey];
    if (!raw) {
      // Not preloaded yet — fetch then start
      loadRawWav(currentKey).then((loaded) => {
        if (loaded) startPlayback();
      });
      return;
    }

    const blobEntry = getSpeedBlob(currentKey, currentSpeed);
    if (!blobEntry) return;

    if (offsetSeconds >= raw.realDuration - 0.02) {
      offsetSeconds = 0;
    }

    const frac = raw.realDuration > 0 ? offsetSeconds / raw.realDuration : 0;
    const targetAudioTime = frac * blobEntry.duration;

    if (audioEl.src !== blobEntry.url) {
      audioEl.src = blobEntry.url;
    }
    audioEl.volume = 1.0;
    audioEl.muted = false;
    try {
      audioEl.currentTime = targetAudioTime;
    } catch (_) {
      audioEl.addEventListener(
        "loadedmetadata",
        () => {
          try {
            audioEl.currentTime = targetAudioTime;
          } catch (__) {}
        },
        { once: true }
      );
    }

    const playPromise = audioEl.play();
    isPlaying = true;
    els.playBtn.textContent = "Pause";
    els.playhead.classList.add("visible");
    tickPlayhead();

    console.info(
      "[bat-player] <audio> playing",
      currentKey,
      "speed=", currentSpeed,
      "wallDur=", blobEntry.duration.toFixed(2) + "s"
    );

    if (playPromise && typeof playPromise.catch === "function") {
      playPromise.catch((err) => {
        isPlaying = false;
        els.playBtn.textContent = "Play Audio";
        els.status.textContent = "Playback blocked: " + (err && err.message ? err.message : String(err));
        console.error("[bat-player] play() rejected:", err);
      });
    }
  }

  function stopPlayback(resetToZero) {
    const raw = rawCache[currentKey];
    if (isPlaying) {
      offsetSeconds = resetToZero ? 0 : getCurrentClipTime();
    } else if (resetToZero) {
      offsetSeconds = 0;
    }

    isPlaying = false;
    if (audioEl) {
      audioEl.pause();
      if (resetToZero) {
        try {
          audioEl.currentTime = 0;
        } catch (_) {}
      }
    }
    cancelAnimationFrame(rafId);
    els.playBtn.textContent = "Play Audio";

    if (resetToZero) {
      els.playhead.classList.remove("visible");
      setPlayheadFraction(0);
    }
    updateTimeReadout(offsetSeconds, raw ? raw.realDuration : 3.0);
  }

  function togglePlay() {
    if (isPlaying) {
      stopPlayback(false);
    } else {
      startPlayback();
    }
  }

  function tickPlayhead() {
    const raw = rawCache[currentKey];
    if (!isPlaying || !raw) return;
    const t = getCurrentClipTime();
    const frac = Math.max(0, Math.min(1, t / raw.realDuration));
    setPlayheadFraction(frac);
    updateTimeReadout(t, raw.realDuration);
    rafId = requestAnimationFrame(tickPlayhead);
  }

  function setPlayheadFraction(frac) {
    els.playhead.style.left = (frac * 100).toFixed(2) + "%";
  }

  function updateTimeReadout(t, dur) {
    const wallDur = (dur / currentSpeed).toFixed(0);
    els.timeReadout.textContent =
      "Clip: " + t.toFixed(2) + "s / " + dur.toFixed(2) + "s (plays in " + wallDur + "s)";
  }

  function updateFreqReadout() {
    const clip = CLIPS[currentKey];
    const shifted = (clip.peakKhz * currentSpeed).toFixed(1);
    const audible =
      currentSpeed === 1.0
        ? "Inaudible (>20 kHz)"
        : currentSpeed === 0.25
        ? "High audible (~" + shifted + " kHz)"
        : "Crisp audible (~" + shifted + " kHz)";
    els.freqReadout.innerHTML =
      "Speed: <span class='highlight-val'>" +
      currentSpeed +
      "x</span> | " +
      clip.peakKhz +
      " kHz -> <span class='highlight-val'>" +
      audible +
      "</span>";
    const raw = rawCache[currentKey];
    updateTimeReadout(offsetSeconds, raw ? raw.realDuration : 3.0);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
