"""
On-Demand Bioacoustic Spectrogram Generator for Yeo Acoupi
Renders publication-grade ultrasonic (bat) and acoustic (bird) spectrograms directly
from WAV recordings in MinIO S3 using only numpy, Pillow, and Python stdlib wave.

Uses two-tier caching (thread-safe in-memory LRU + bounded local disk cache in
/tmp/spectrogram_cache) so MinIO remains strictly read-only and spectrograms are
never regenerated unnecessarily.
"""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import io
import os
import threading
from typing import Dict, List, Optional, Tuple
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    import streamlit as st
except ImportError:  # pragma: no cover
    st = None

import s3_service

# Increment this version string if rendering parameters/styling change
CACHE_VERSION = "v1"
CACHE_DIR = os.getenv("SPECTROGRAM_CACHE_DIR", "/tmp/spectrogram_cache")
MAX_DISK_CACHE_BYTES = int(os.getenv("SPECTROGRAM_MAX_CACHE_MB", "250")) * 1024 * 1024
MAX_MEMORY_CACHE_ITEMS = int(os.getenv("SPECTROGRAM_MEM_CACHE_ITEMS", "128"))

# Plot dimensions (clean in 3-col gallery and sharp in zoom modal / download)
PLOT_WIDTH = 760
PLOT_HEIGHT = 360
MARGIN_LEFT = 62
MARGIN_RIGHT = 72
MARGIN_TOP = 18
MARGIN_BOTTOM = 42


def _build_inferno_lut() -> np.ndarray:
    """
    Builds a 256x3 uint8 perceptually uniform inferno-style colormap LUT
    with a dark background matching SoX / bioacoustic spectrogram conventions.
    """
    stops = np.array([
        [0.00,   0,   0,   4],
        [0.14,  24,  11,  65],
        [0.28,  74,  12, 107],
        [0.42, 120,  28, 109],
        [0.56, 165,  44,  96],
        [0.70, 207,  68,  70],
        [0.82, 237, 105,  37],
        [0.92, 251, 164,  10],
        [1.00, 252, 255, 164],
    ], dtype=np.float32)

    x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
    lut = np.zeros((256, 3), dtype=np.uint8)
    for ch in range(3):
        lut[:, ch] = np.clip(np.round(np.interp(x, stops[:, 0], stops[:, ch + 1])), 0, 255).astype(np.uint8)
    return lut


_COLORMAP_LUT = _build_inferno_lut()


class _MemoryLRU:
    """Thread-safe bounded in-memory LRU cache for PNG bytes."""

    def __init__(self, max_items: int = MAX_MEMORY_CACHE_ITEMS):
        self._max_items = max_items
        self._data: "OrderedDict[str, bytes]" = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[bytes]:
        with self._lock:
            val = self._data.get(key)
            if val is not None:
                self._data.move_to_end(key)
            return val

    def put(self, key: str, value: bytes) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self._max_items:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


def _get_memory_cache() -> _MemoryLRU:
    """Returns a process/session-shared thread-safe LRU cache."""
    if st is not None:
        try:
            return _st_memory_cache()
        except Exception:
            pass
    return _FALLBACK_MEMORY_CACHE


if st is not None:
    @st.cache_resource
    def _st_memory_cache() -> _MemoryLRU:
        return _MemoryLRU(MAX_MEMORY_CACHE_ITEMS)


_FALLBACK_MEMORY_CACHE = _MemoryLRU(MAX_MEMORY_CACHE_ITEMS)
_DISK_LOCK = threading.Lock()


def _load_font(size: int) -> ImageFont.ImageFont:
    """Loads a crisp sans-serif font, falling back gracefully to Pillow default."""
    candidate_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for path in candidate_paths:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _decode_wav_bytes(wav_bytes: bytes) -> Tuple[np.ndarray, int]:
    """
    Decodes uncompressed PCM WAV bytes into mono float32 samples in [-1.0, 1.0]
    and returns (samples, sample_rate).
    """
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if not raw or sample_rate <= 0:
        raise ValueError("Empty or invalid WAV recording")

    if sampwidth == 2:
        audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sampwidth == 1:
        audio = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sampwidth == 3:
        raw_u8 = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        int32 = (
            raw_u8[:, 0].astype(np.int32)
            | (raw_u8[:, 1].astype(np.int32) << 8)
            | (raw_u8[:, 2].astype(np.int32) << 16)
        )
        # Sign-extend 24-bit two's complement
        int32 = np.where(int32 & 0x800000, int32 - 0x1000000, int32)
        audio = int32.astype(np.float32) / 8388608.0
    elif sampwidth == 4:
        audio = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sampwidth} bytes")

    if n_channels > 1:
        usable = (audio.size // n_channels) * n_channels
        audio = audio[:usable].reshape(-1, n_channels).mean(axis=1)

    return audio, sample_rate


def _nice_tick_step(span: float, target_ticks: int = 6) -> float:
    """Chooses a human-friendly tick interval for frequency or time axes."""
    if span <= 0:
        return 1.0
    raw = span / max(1, target_ticks)
    mag = 10.0 ** np.floor(np.log10(raw))
    norm = raw / mag
    if norm <= 1.2:
        step = 1.0 * mag
    elif norm <= 2.5:
        step = 2.0 * mag
    elif norm <= 5.5:
        step = 5.0 * mag
    else:
        step = 10.0 * mag
    return float(step)


def generate_spectrogram_from_wav_bytes(
    wav_bytes: bytes,
    taxa: str = "bat",
) -> bytes:
    """
    Computes an STFT spectrogram in pure numpy and renders an annotated PNG
    (with frequency kHz axis, time s axis, and dBFS colorbar) using Pillow.

    - Bat WAVs (e.g. 256 kHz / 192 kHz): renders full ultrasonic range (0 to Nyquist kHz)
    - Bird WAVs (e.g. 48 kHz): renders acoustic bird range (0 to 12 kHz, capped at Nyquist)
    """
    audio, sr = _decode_wav_bytes(wav_bytes)
    is_bat = taxa.lower() == "bat"
    nyquist = sr / 2.0
    duration_s = len(audio) / float(sr)

    # STFT parameters tuned for bioacoustics
    if is_bat:
        n_fft = 1024 if sr >= 128000 else 512
        fmin_hz = 0.0
        fmax_hz = nyquist
        target_frames = 900
    else:
        n_fft = 1024 if sr >= 32000 else 512
        fmin_hz = 0.0
        fmax_hz = min(12000.0, nyquist)
        target_frames = 760

    # Zero-pad very short clips so at least 2 frames exist
    if len(audio) < n_fft + 64:
        audio = np.pad(audio, (0, n_fft + 64 - len(audio)), mode="constant")

    hop = max(64, (len(audio) - n_fft) // target_frames)

    # Vectorized framed STFT (zero-copy sliding window view)
    frames = np.lib.stride_tricks.sliding_window_view(audio, n_fft)[::hop]
    window = np.hanning(n_fft).astype(np.float32)
    win_gain = float(window.sum())

    # Compute one-sided FFT magnitude -> dBFS
    windowed = frames * window[None, :]
    spectrum = np.fft.rfft(windowed, axis=1)
    mag = np.abs(spectrum).astype(np.float32) * (2.0 / win_gain)
    mag[:, 0] *= 0.5
    if n_fft % 2 == 0:
        mag[:, -1] *= 0.5

    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)
    freq_mask = (freqs >= fmin_hz) & (freqs <= fmax_hz)
    if not np.any(freq_mask):
        freq_mask[:] = True

    mag_band = mag[:, freq_mask].T  # shape: (n_freq_bins, n_time_frames)
    db = 20.0 * np.log10(np.maximum(mag_band, 1e-10))

    # Adaptive dBFS scaling anchored to prevent pure background noise from blowing up
    p998 = float(np.percentile(db, 99.8))
    p10 = float(np.percentile(db, 10.0))
    vmax = min(0.0, max(p998 + 4.0, -35.0))
    vmin = max(-120.0, min(p10 - 6.0, vmax - 60.0))
    if vmax - vmin > 90.0:
        vmin = vmax - 90.0
    if vmax - vmin < 45.0:
        vmin = max(-120.0, vmax - 45.0)

    # Normalize to [0, 255], apply inferno LUT, flip so low freq is at bottom
    norm = np.clip((db - vmin) / max(vmax - vmin, 1e-6), 0.0, 1.0)
    idx = np.round(norm * 255.0).astype(np.uint8)[::-1, :]
    rgb = _COLORMAP_LUT[idx]

    spec_img = Image.fromarray(rgb, mode="RGB").resize(
        (PLOT_WIDTH, PLOT_HEIGHT),
        resample=Image.Resampling.BILINEAR,
    )

    # Compose full annotated figure
    total_w = MARGIN_LEFT + PLOT_WIDTH + MARGIN_RIGHT
    total_h = MARGIN_TOP + PLOT_HEIGHT + MARGIN_BOTTOM
    canvas = Image.new("RGB", (total_w, total_h), color=(8, 10, 15))
    canvas.paste(spec_img, (MARGIN_LEFT, MARGIN_TOP))

    draw = ImageDraw.Draw(canvas)
    font_tick = _load_font(11)
    font_label = _load_font(12)

    axis_color = (210, 218, 228)
    tick_color = (180, 190, 205)

    x0, y0 = MARGIN_LEFT, MARGIN_TOP
    x1, y1 = MARGIN_LEFT + PLOT_WIDTH - 1, MARGIN_TOP + PLOT_HEIGHT - 1
    draw.rectangle([x0, y0, x1, y1], outline=axis_color, width=1)

    # --- Y-Axis: Frequency (kHz) ---
    fmin_khz = fmin_hz / 1000.0
    fmax_khz = fmax_hz / 1000.0
    freq_span_khz = max(fmax_khz - fmin_khz, 1e-3)
    if is_bat:
        f_step = 20.0 if fmax_khz > 100 else (15.0 if fmax_khz > 70 else 10.0)
    else:
        f_step = 2.0 if fmax_khz <= 14 else _nice_tick_step(freq_span_khz, target_ticks=6)

    f_tick = np.ceil(fmin_khz / f_step) * f_step
    while f_tick <= fmax_khz + 1e-6:
        frac = (f_tick - fmin_khz) / freq_span_khz
        py = int(round(y1 - frac * (PLOT_HEIGHT - 1)))
        draw.line([(x0 - 5, py), (x0, py)], fill=tick_color, width=1)
        label = f"{int(round(f_tick))}" if abs(f_tick - round(f_tick)) < 1e-3 else f"{f_tick:.1f}"
        bbox = draw.textbbox((0, 0), label, font=font_tick)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((x0 - 8 - tw, py - th // 2 - 1), label, fill=axis_color, font=font_tick)
        f_tick += f_step

    # Rotated Y-axis title: "Frequency (kHz)"
    y_title = "Frequency (kHz)"
    tb = draw.textbbox((0, 0), y_title, font=font_label)
    yt_w, yt_h = tb[2] - tb[0] + 6, tb[3] - tb[1] + 6
    txt_img = Image.new("RGBA", (yt_w, yt_h), (0, 0, 0, 0))
    txt_draw = ImageDraw.Draw(txt_img)
    txt_draw.text((3, 2), y_title, fill=(*axis_color, 255), font=font_label)
    rot_txt = txt_img.rotate(90, expand=True)
    canvas.paste(
        rot_txt,
        (6, y0 + (PLOT_HEIGHT - rot_txt.height) // 2),
        rot_txt,
    )

    # --- X-Axis: Time (s) ---
    t_step = 0.5 if duration_s <= 4.5 else _nice_tick_step(duration_s, target_ticks=6)
    t_tick = 0.0
    while t_tick <= duration_s + 1e-6:
        frac = t_tick / max(duration_s, 1e-6)
        px = int(round(x0 + frac * (PLOT_WIDTH - 1)))
        draw.line([(px, y1), (px, y1 + 5)], fill=tick_color, width=1)
        label = f"{int(round(t_tick))}" if abs(t_tick - round(t_tick)) < 1e-3 else f"{t_tick:.1f}"
        bbox = draw.textbbox((0, 0), label, font=font_tick)
        tw = bbox[2] - bbox[0]
        draw.text((px - tw // 2, y1 + 7), label, fill=axis_color, font=font_tick)
        t_tick += t_step

    x_title = "Time (s)"
    xb = draw.textbbox((0, 0), x_title, font=font_label)
    xt_w = xb[2] - xb[0]
    draw.text((x0 + (PLOT_WIDTH - xt_w) // 2, total_h - 19), x_title, fill=axis_color, font=font_label)

    # --- Right Colorbar (dBFS) ---
    cb_x0 = x1 + 14
    cb_w = 12
    cb_y0 = y0 + 10
    cb_h = PLOT_HEIGHT - 32
    cb_vals = np.linspace(255, 0, cb_h, dtype=np.float32)
    cb_idx = np.round(cb_vals).astype(np.uint8)[:, None]
    cb_rgb = np.repeat(_COLORMAP_LUT[cb_idx], cb_w, axis=1)
    canvas.paste(Image.fromarray(cb_rgb, mode="RGB"), (cb_x0, cb_y0))
    draw.rectangle([cb_x0, cb_y0, cb_x0 + cb_w - 1, cb_y0 + cb_h - 1], outline=axis_color, width=1)

    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        db_val = vmax - frac * (vmax - vmin)
        py = int(round(cb_y0 + frac * (cb_h - 1)))
        draw.line([(cb_x0 + cb_w, py), (cb_x0 + cb_w + 3, py)], fill=tick_color, width=1)
        lbl = f"{int(round(db_val))}"
        lb = draw.textbbox((0, 0), lbl, font=font_tick)
        lh = lb[3] - lb[1]
        draw.text((cb_x0 + cb_w + 6, py - lh // 2 - 1), lbl, fill=axis_color, font=font_tick)

    cb_unit = "dBFS"
    ub = draw.textbbox((0, 0), cb_unit, font=font_tick)
    uw = ub[2] - ub[0]
    draw.text((cb_x0 + (cb_w - uw) // 2 + 8, cb_y0 + cb_h + 7), cb_unit, fill=axis_color, font=font_tick)

    # Quantize to 256-color indexed PNG (~3x smaller with no perceptible loss)
    indexed = canvas.quantize(
        colors=256,
        method=Image.Quantize.FASTOCTREE,
        dither=Image.Dither.NONE,
    )
    buf = io.BytesIO()
    indexed.save(buf, format="PNG", compress_level=6)
    return buf.getvalue()


def _make_cache_key(wav_key: str, taxa: str, etag: str = "", size_bytes: int = 0) -> str:
    cfg = s3_service.load_s3_config()
    bucket = cfg.get("BUCKET_NAME", "yeo")
    raw = f"{CACHE_VERSION}|{bucket}|{wav_key}|{etag}|{size_bytes}|{taxa.lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _disk_cache_path(cache_key: str, cache_dir: str = CACHE_DIR) -> str:
    return os.path.join(cache_dir, f"{cache_key}.png")


def _evict_disk_cache_if_needed(cache_dir: str = CACHE_DIR, max_bytes: int = MAX_DISK_CACHE_BYTES) -> None:
    """Enforces an upper bound on local disk cache size using mtime-based LRU eviction."""
    with _DISK_LOCK:
        if not os.path.isdir(cache_dir):
            return
        entries = []
        total_size = 0
        for name in os.listdir(cache_dir):
            if not name.endswith(".png"):
                continue
            full_path = os.path.join(cache_dir, name)
            try:
                st_info = os.stat(full_path)
            except OSError:
                continue
            entries.append((st_info.st_mtime, st_info.st_size, full_path))
            total_size += st_info.st_size

        if total_size <= max_bytes:
            return

        target_bytes = int(max_bytes * 0.8)
        entries.sort(key=lambda item: item[0])  # oldest first
        for _, fsize, full_path in entries:
            if total_size <= target_bytes:
                break
            try:
                os.remove(full_path)
                total_size -= fsize
            except OSError:
                pass


def _read_disk_cache(cache_key: str, cache_dir: str = CACHE_DIR) -> Optional[bytes]:
    path = _disk_cache_path(cache_key, cache_dir)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "rb") as f:
            data = f.read()
        if data:
            try:
                os.utime(path, None)  # refresh mtime for LRU
            except OSError:
                pass
            return data
    except OSError:
        return None
    return None


def _write_disk_cache(cache_key: str, png_bytes: bytes, cache_dir: str = CACHE_DIR) -> None:
    try:
        os.makedirs(cache_dir, exist_ok=True)
        dest_path = _disk_cache_path(cache_key, cache_dir)
        tmp_path = f"{dest_path}.tmp.{os.getpid()}.{threading.get_ident()}"
        with open(tmp_path, "wb") as f:
            f.write(png_bytes)
        os.replace(tmp_path, dest_path)
        _evict_disk_cache_if_needed(cache_dir=cache_dir)
    except OSError as e:
        print(f"Warning: could not write spectrogram disk cache: {e}")


def get_or_generate_spectrogram(
    wav_key: str,
    taxa: str = "bat",
    etag: str = "",
    size_bytes: int = 0,
    cache_dir: str = CACHE_DIR,
) -> bytes:
    """
    Returns spectrogram PNG bytes for an S3 WAV key using:
      1. Thread-safe in-memory LRU cache
      2. Bounded local disk cache (/tmp/spectrogram_cache)
      3. Server-side boto3 WAV fetch + pure-numpy/Pillow rendering
    """
    cache_key = _make_cache_key(wav_key, taxa, etag=etag, size_bytes=size_bytes)
    mem_cache = _get_memory_cache()

    # 1. Memory cache hit
    cached = mem_cache.get(cache_key)
    if cached is not None:
        return cached

    # 2. Disk cache hit
    disk_bytes = _read_disk_cache(cache_key, cache_dir=cache_dir)
    if disk_bytes is not None:
        mem_cache.put(cache_key, disk_bytes)
        return disk_bytes

    # 3. Fetch WAV from MinIO (read-only) and generate PNG
    wav_bytes = s3_service.fetch_object_bytes(wav_key)
    png_bytes = generate_spectrogram_from_wav_bytes(wav_bytes, taxa=taxa)

    mem_cache.put(cache_key, png_bytes)
    _write_disk_cache(cache_key, png_bytes, cache_dir=cache_dir)
    return png_bytes


def make_time_expanded_wav(wav_bytes: bytes, playback_rate: float = 0.1) -> bytes:
    """
    Creates an audible time-expanded PCM WAV by scaling only the WAV header sample rate
    (e.g. 256 kHz @ 0.1x -> 25.6 kHz). Zero DSP/resampling, preserves all ultrasound
    shifted cleanly into human hearing range, and plays natively in HTML5 <audio>.
    """
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        orig_sr = wf.getframerate()
        raw_frames = wf.readframes(wf.getnframes())

    if orig_sr <= 0 or not raw_frames:
        raise ValueError("Empty or invalid WAV recording")

    target_sr = int(round(orig_sr * float(playback_rate)))
    target_sr = max(8000, min(96000, target_sr))

    out = io.BytesIO()
    with wave.open(out, "wb") as wf_out:
        wf_out.setnchannels(n_channels)
        wf_out.setsampwidth(sampwidth)
        wf_out.setframerate(target_sr)
        wf_out.writeframes(raw_frames)
    return out.getvalue()


def _get_time_expanded_wav_impl(wav_key: str, playback_rate: float = 0.1, etag: str = "") -> bytes:
    """Fetches a bat WAV from MinIO server-side and returns a time-expanded WAV."""
    wav_bytes = s3_service.fetch_object_bytes(wav_key)
    return make_time_expanded_wav(wav_bytes, playback_rate=playback_rate)


if st is not None:
    get_time_expanded_wav = st.cache_data(max_entries=48, show_spinner=False)(_get_time_expanded_wav_impl)
else:
    get_time_expanded_wav = _get_time_expanded_wav_impl


def is_page_cached(
    page_items: List[Dict],
    taxa: str = "bat",
    cache_dir: str = CACHE_DIR,
) -> bool:
    """Returns True if every item on the page is already cached in memory or on disk."""
    mem_cache = _get_memory_cache()
    for item in page_items:
        cache_key = _make_cache_key(
            item["wav_key"],
            taxa,
            etag=item.get("etag", ""),
            size_bytes=item.get("size_bytes", 0),
        )
        if mem_cache.get(cache_key) is not None:
            continue
        if not os.path.exists(_disk_cache_path(cache_key, cache_dir)):
            return False
    return True


def resolve_page_spectrograms(
    page_items: List[Dict],
    taxa: str = "bat",
    max_workers: int = 6,
) -> Dict[str, Dict]:
    """
    Resolves spectrograms for the active gallery page (typically <=12 items) in parallel.
    Serves memory/disk cache hits immediately and fans out misses via ThreadPoolExecutor.

    Returns a dict keyed by item['wav_key'] with:
      - bytes: PNG bytes on success, else None
      - error: error string on failure, else None
    """
    results: Dict[str, Dict] = {}
    to_generate: List[Dict] = []
    mem_cache = _get_memory_cache()

    for item in page_items:
        wav_key = item["wav_key"]
        cache_key = _make_cache_key(
            wav_key,
            taxa,
            etag=item.get("etag", ""),
            size_bytes=item.get("size_bytes", 0),
        )
        cached = mem_cache.get(cache_key)
        if cached is not None:
            results[wav_key] = {"bytes": cached, "error": None}
        else:
            to_generate.append(item)

    if not to_generate:
        return results

    workers = max(1, min(max_workers, len(to_generate)))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        future_map = {
            executor.submit(
                get_or_generate_spectrogram,
                item["wav_key"],
                taxa,
                item.get("etag", ""),
                item.get("size_bytes", 0),
            ): item["wav_key"]
            for item in to_generate
        }
        for future in as_completed(future_map):
            wav_key = future_map[future]
            try:
                png_bytes = future.result()
                results[wav_key] = {"bytes": png_bytes, "error": None}
            except Exception as e:
                results[wav_key] = {"bytes": None, "error": str(e)}

    return results
