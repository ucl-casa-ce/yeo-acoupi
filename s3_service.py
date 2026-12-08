"""
S3 Media Service for Yeo Acoupi
Provides WAV-first discovery, listing, and URL generation for bioacoustic audio
recordings stored in the unified Silo / MinIO S3 layout:
    <device_folder>/recordings/<bats|birds>/<year>/<month>/<day>/*.wav
"""

import os
import re
from concurrent.futures import ThreadPoolExecutor
import boto3
from botocore.config import Config
import toml
from datetime import datetime, timezone
from typing import Dict, List, Optional
import streamlit as st

# Hardware MAC mappings for deployed nodes (including historical UNOQ-10/11/12 IDs)
DEVICE_TO_MAC = {
    "UNOQ-10-YV": "14:b5:cd:ea:1e:6d",
    "UNOQ-11-YV": "14:b5:cd:ea:1d:a5",
    "UNOQ-12-YV": "14:b5:cd:ea:07:9f",
    "UNOQ-13-YV": "14:b5:cd:ea:1a:19",
    "UNOQ-14-YV": "14:b5:cd:e9:a9:c7",
    "UNOQ-15-YV": "14:b5:cd:ea:42:3f",
    "UNOQ-17-YV": "14:b5:cd:ea:c5:4b",
    "UNOQ-18-YV": "14:b5:cd:ea:08:1b",
    "UNOQ-19-YV": "14:b5:cd:e9:65:17",
    "UNOQ-20-YV": "14:b5:cd:ea:22:55",
    "UNOQ-21-YV": "14:b5:cd:e8:b1:43",
    "UNOQ-22-YV": "14:b5:cd:e9:f5:eb",
    "UNOQ-23-YV": "14:b5:cd:e9:66:db",
    "UNOQ-24-YV": "14:b5:cd:ea:27:27",
    "UNOQ-25-YV": "14:b5:cd:e9:5c:13",
    "UNOQ-29-YV": "14:b5:cd:ea:1e:6d",
    "UNOQ-30-YV": "14:b5:cd:ea:1d:a5",
    "UNOQ-31-YV": "14:b5:cd:ea:07:9f",
}

# Known lab / test nodes (number -> MAC & friendly name)
LAB_DEVICE_NUM_TO_META = {
    "2": {"mac": "14:b5:cd:ea:f9:f5", "name": "UNOQ-2-allotment-wifi"},
    "3": {"mac": "a8-40-41-4a-65-5d-11-3c", "name": "UNOQ-3-garden-lab-LA66"},
    "4": {"mac": "14:b5:cd:ea:9c:27", "name": "UNOQ-4-allotment-cellular"},
    "6": {"mac": "14:b5:cd:ea:12:1f", "name": "UNOQ-6-garden-lab"},
    "7": {"mac": "a8:40:41:6a:c9:5d:11:3d", "name": "UNOQ-7-lab-LA66"},
}

# Backward-compatible aliases kept for external imports
S3_FOLDER_TO_MAC = dict(DEVICE_TO_MAC)
S3_FOLDER_TO_DEVICE_NAME = {k: k for k in DEVICE_TO_MAC}

_LOWER_DEVICE_TO_MAC = {k.lower(): v for k, v in DEVICE_TO_MAC.items()}
_MAC_TO_DEVICE_NAME = {
    mac.lower(): name
    for name, mac in DEVICE_TO_MAC.items()
    if name not in ("UNOQ-10-YV", "UNOQ-11-YV", "UNOQ-12-YV")
}
for _meta in LAB_DEVICE_NUM_TO_META.values():
    _MAC_TO_DEVICE_NAME[_meta["mac"].lower()] = _meta["name"]

_UNOQ_NUM_RE = re.compile(r"^(?:yeo[-_])?t?unoq[-_]?(\d+)(?:[-_].*)?$", re.IGNORECASE)
_MAC_RE = re.compile(r"^[0-9a-f]{2}(?:[:-][0-9a-f]{2}){5,7}$", re.IGNORECASE)
_TS_COMPACT_RE = re.compile(r"(\d{8})_(\d{6})")
_TS_ISO_RE = re.compile(r"(\d{4})-?(\d{2})-?(\d{2})[_T-](\d{2})[:-]?(\d{2})[:-]?(\d{2})")
_UUID_RE = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", re.IGNORECASE)


def natural_sort_key(s: str):
    """Sort strings with embedded numbers naturally (e.g. UNOQ-2 before UNOQ-10)."""
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r"(\d+)", str(s))]


def _extract_device_number(identifier: str) -> Optional[str]:
    """Extracts the numeric node ID from device names like UNOQ-24-YV or yeo-unoq-2."""
    m = _UNOQ_NUM_RE.match(identifier.strip())
    return str(int(m.group(1))) if m else None


def _is_evidence_path(key: str) -> bool:
    """Returns True if any path segment starts with 'evidence-'."""
    return any(p.startswith("evidence-") for p in key.strip("/").lower().split("/"))


def get_friendly_device_name(s3_folder: str, deployments: Optional[Dict] = None) -> str:
    """
    Resolves a human-friendly display name for a top-level S3 device folder
    (e.g. UNOQ-24-YV, yeo-unoq-2, or a MAC folder).
    """
    if not s3_folder:
        return s3_folder
    clean = s3_folder.strip()
    low = clean.lower()

    if low in _MAC_TO_DEVICE_NAME:
        return _MAC_TO_DEVICE_NAME[low]

    if deployments:
        candidate_lowers = {c.lower() for c in get_device_identifiers(clean, deployments=None)}
        for dev_id, info in deployments.items():
            dname = (info or {}).get("name", "")
            if dev_id.lower() in candidate_lowers or (dname and dname.lower() in candidate_lowers):
                if dname:
                    return dname

    if re.match(r"^unoq-\d+-yv$", low):
        return clean.upper()

    num = _extract_device_number(clean)
    if num and num in LAB_DEVICE_NUM_TO_META and not low.endswith("-yv"):
        return LAB_DEVICE_NUM_TO_META[num]["name"]

    return clean


def get_device_identifiers(s3_folder: str, deployments: Optional[Dict] = None) -> List[str]:
    """
    Returns all candidate InfluxDB device_id / MQTT topic identifiers for a given
    S3 folder name (UNOQ-10-YV, UNOQ-24-YV, yeo-unoq-2, case variants, and MACs).
    """
    if not s3_folder:
        return []

    clean = s3_folder.strip()
    low = clean.lower()
    identifiers: List[str] = []
    seen = set()

    def _add(val: Optional[str]):
        if not val:
            return
        v = str(val).strip()
        if v and v not in seen:
            seen.add(v)
            identifiers.append(v)

    _add(clean)
    _add(clean.lower())

    if low in _LOWER_DEVICE_TO_MAC:
        _add(_LOWER_DEVICE_TO_MAC[low])

    num = _extract_device_number(clean)
    if num is not None:
        canonical_yv = f"UNOQ-{num}-YV"
        _add(canonical_yv)
        _add(canonical_yv.lower())
        _add(f"yeo-unoq-{num}")
        _add(f"unoq-{num}")
        if canonical_yv.lower() in _LOWER_DEVICE_TO_MAC:
            _add(_LOWER_DEVICE_TO_MAC[canonical_yv.lower()])
        if num in LAB_DEVICE_NUM_TO_META and not low.endswith("-yv"):
            _add(LAB_DEVICE_NUM_TO_META[num]["mac"])
            _add(LAB_DEVICE_NUM_TO_META[num]["name"])

    if deployments:
        current_lowers = {x.lower() for x in identifiers}
        for dev_id, info in deployments.items():
            dname = str((info or {}).get("name", "")).strip()
            dev_id_str = str(dev_id).strip()
            matched = (
                dev_id_str.lower() in current_lowers
                or (dname and dname.lower() in current_lowers)
            )
            if not matched and num is not None and dname:
                if _extract_device_number(dname) == num:
                    matched = True
            if matched:
                _add(dev_id_str)
                if dname:
                    _add(dname)
                    _add(dname.lower())

    return identifiers


def load_s3_config() -> dict:
    """Loads S3 credentials and endpoint configuration."""
    # 1. Check Streamlit secrets
    try:
        if hasattr(st, "secrets") and "s3" in st.secrets:
            return dict(st.secrets["s3"])
    except Exception:
        pass

    # 2. Check local .streamlit/secrets.toml
    secrets_path = os.path.join(os.path.dirname(__file__), ".streamlit", "secrets.toml")
    if os.path.exists(secrets_path):
        try:
            data = toml.load(secrets_path)
            if "s3" in data:
                return data["s3"]
        except Exception:
            pass

    # 3. Fallback environment variables (support both S3_* and STREAMLIT_S3_* prefixes)
    return {
        "ENDPOINT_URL": os.getenv("STREAMLIT_S3_ENDPOINT_URL") or os.getenv("S3_ENDPOINT_URL", "https://buckets.cetools.org"),
        "ACCESS_KEY": os.getenv("STREAMLIT_S3_ACCESS_KEY") or os.getenv("S3_ACCESS_KEY", ""),
        "SECRET_KEY": os.getenv("STREAMLIT_S3_SECRET_KEY") or os.getenv("S3_SECRET_KEY", ""),
        "BUCKET_NAME": os.getenv("STREAMLIT_S3_BUCKET_NAME") or os.getenv("S3_BUCKET_NAME", "yeo"),
    }


def _build_s3_client(endpoint: str, access_key: str, secret_key: str):
    if not endpoint.startswith("http"):
        endpoint = "https://" + endpoint
    return boto3.client(
        "s3",
        region_name="us-east-1",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            max_pool_connections=20,
            retries={"max_attempts": 3, "mode": "standard"},
        ),
    )


@st.cache_resource
def _get_cached_s3_client(endpoint: str, access_key: str, secret_key: str):
    return _build_s3_client(endpoint, access_key, secret_key)


def get_s3_client():
    """Initializes and returns a pooled boto3 S3 client."""
    cfg = load_s3_config()
    endpoint = cfg.get("ENDPOINT_URL", "https://buckets.cetools.org")
    access_key = cfg.get("ACCESS_KEY", "")
    secret_key = cfg.get("SECRET_KEY", "")
    try:
        return _get_cached_s3_client(endpoint, access_key, secret_key)
    except Exception:
        return _build_s3_client(endpoint, access_key, secret_key)


def fetch_object_bytes(key: str) -> bytes:
    """Downloads a single object's bytes from the configured S3 bucket (read-only)."""
    cfg = load_s3_config()
    bucket = cfg.get("BUCKET_NAME", "yeo")
    s3 = get_s3_client()
    resp = s3.get_object(Bucket=bucket, Key=key)
    body = resp["Body"]
    try:
        return body.read()
    finally:
        body.close()


def get_audio_url(wav_key: str, expires_in: int = 3600) -> str:
    """
    Returns a browser-accessible GET URL for a WAV object.
    Uses a path-style SigV4 presigned URL when credentials are available so both
    public and private MinIO prefixes work seamlessly, falling back to a direct URL.
    """
    cfg = load_s3_config()
    bucket = cfg.get("BUCKET_NAME", "yeo")
    endpoint = cfg.get("ENDPOINT_URL", "https://buckets.cetools.org").rstrip("/")
    if not endpoint.startswith("http"):
        endpoint = "https://" + endpoint

    if cfg.get("ACCESS_KEY") and cfg.get("SECRET_KEY"):
        try:
            s3 = get_s3_client()
            url = s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket, "Key": wav_key},
                ExpiresIn=expires_in,
            )
            if isinstance(url, str) and url.startswith("http"):
                return url
        except Exception:
            pass

    return f"{endpoint}/{bucket}/{wav_key}"


def resolve_s3_folder(device_identifier: str) -> str:
    """Resolves a device identifier to its canonical S3 folder name."""
    clean = device_identifier.strip()
    low = clean.lower()
    if low in _MAC_TO_DEVICE_NAME:
        return _MAC_TO_DEVICE_NAME[low]
    if re.match(r"^unoq-\d+-yv$", low):
        return clean.upper()
    return clean


def _is_device_folder(folder_name: str) -> bool:
    """Returns True if a top-level S3 prefix looks like an Acoupi device folder."""
    low = folder_name.strip().lower()
    if not low or low.startswith(".") or low.startswith("evidence-"):
        return False
    return ("unoq" in low) or bool(_MAC_RE.match(low))


@st.cache_data(ttl=300)
def list_available_s3_devices() -> List[str]:
    """Lists top-level device folders available in the S3 bucket (naturally sorted)."""
    cfg = load_s3_config()
    bucket = cfg.get("BUCKET_NAME", "yeo")
    try:
        s3 = get_s3_client()
        paginator = s3.get_paginator("list_objects_v2")
        folders = set()
        for page in paginator.paginate(Bucket=bucket, Delimiter="/"):
            for p in page.get("CommonPrefixes", []):
                name = p["Prefix"].rstrip("/")
                if _is_device_folder(name):
                    folders.add(name)
        return sorted(folders, key=natural_sort_key)
    except Exception as e:
        print(f"Error listing S3 devices: {e}")
        return ["UNOQ-10-YV", "UNOQ-11-YV", "UNOQ-12-YV"]


def _audio_base_prefix(s3_folder: str, taxa: str) -> str:
    """Returns the unified audio root prefix: <device>/recordings/<bats|birds>/"""
    audio_folder = "bats" if taxa.lower() == "bat" else "birds"
    return f"{s3_folder}/recordings/{audio_folder}/"


def _list_common_prefixes(s3, bucket: str, prefix: str) -> List[str]:
    """Lists all immediate child prefixes under a prefix using pagination."""
    paginator = s3.get_paginator("list_objects_v2")
    prefixes: List[str] = []
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix, Delimiter="/"):
        for p in page.get("CommonPrefixes", []):
            prefixes.append(p["Prefix"])
    return prefixes


@st.cache_data(ttl=300)
def list_available_dates(s3_folder: str, taxa: str = "bat") -> List[str]:
    """
    Finds all distinct YYYY-MM-DD dates with WAV recordings under
    <device>/recordings/<bats|birds>/YYYY/M/D/ using fast S3 delimiter walking.
    """
    cfg = load_s3_config()
    bucket = cfg.get("BUCKET_NAME", "yeo")
    base_prefix = _audio_base_prefix(s3_folder, taxa)

    found_dates = set()
    try:
        s3 = get_s3_client()
        for y_prefix in _list_common_prefixes(s3, bucket, base_prefix):
            y_str = y_prefix.rstrip("/").split("/")[-1]
            if not y_str.isdigit():
                continue
            year = int(y_str)

            for m_prefix in _list_common_prefixes(s3, bucket, y_prefix):
                m_str = m_prefix.rstrip("/").split("/")[-1]
                if not m_str.isdigit():
                    continue
                month = int(m_str)

                for d_prefix in _list_common_prefixes(s3, bucket, m_prefix):
                    d_str = d_prefix.rstrip("/").split("/")[-1]
                    if not d_str.isdigit():
                        continue
                    day = int(d_str)

                    try:
                        date_obj = datetime(year, month, day)
                        found_dates.add(date_obj.strftime("%Y-%m-%d"))
                    except ValueError:
                        continue

    except Exception as e:
        print(f"Error discovering dates on S3 for {s3_folder}: {e}")

    return sorted(list(found_dates), reverse=True)


def _parse_timestamp_from_filename(filename: str) -> Optional[datetime]:
    """Extracts a UTC datetime from recording filenames."""
    match = _TS_COMPACT_RE.search(filename)
    if match:
        date_part, time_part = match.groups()
        try:
            return datetime.strptime(f"{date_part}_{time_part}", "%Y%m%d_%H%M%S").replace(
                tzinfo=timezone.utc
            )
        except ValueError:
            pass

    match = _TS_ISO_RE.search(filename)
    if match:
        y, mo, d, h, mi, s = match.groups()
        try:
            return datetime(int(y), int(mo), int(d), int(h), int(mi), int(s), tzinfo=timezone.utc)
        except ValueError:
            pass

    return None


def _extract_date_from_key(wav_key: str) -> Optional[str]:
    """Extracts YYYY-MM-DD from S3 key path segments (<device>/recordings/<taxa>/YYYY/M/D/file.wav)."""
    parts = wav_key.strip("/").split("/")
    for i in range(len(parts) - 3):
        y_s, m_s, d_s = parts[i], parts[i + 1], parts[i + 2]
        if y_s.isdigit() and len(y_s) == 4 and m_s.isdigit() and d_s.isdigit():
            try:
                return datetime(int(y_s), int(m_s), int(d_s)).strftime("%Y-%m-%d")
            except ValueError:
                continue
    return None


def _build_recording_dict(wav_key: str, obj: Dict, is_bat: bool, include_audio_url: bool = True) -> Dict:
    """Normalizes an S3 WAV object into a standard recording dictionary."""
    filename = wav_key.split("/")[-1]
    stem = filename.rsplit(".", 1)[0]
    timestamp_dt = _parse_timestamp_from_filename(filename)

    if timestamp_dt:
        date_str = timestamp_dt.strftime("%Y-%m-%d")
        time_display = timestamp_dt.strftime("%H:%M:%S UTC")
        datetime_display = timestamp_dt.strftime("%Y-%m-%d · %H:%M:%S UTC")
    else:
        date_str = _extract_date_from_key(wav_key) or "Unknown Date"
        time_display = "Unknown Time"
        datetime_display = f"{date_str} · Unknown Time"

    uuid_val = ""
    uuid_match = _UUID_RE.search(filename)
    if uuid_match:
        uuid_val = uuid_match.group(1)

    etag = str(obj.get("ETag", "")).strip('"')

    return {
        "filename": filename,
        "stem": stem,
        "wav_key": wav_key,
        "audio_url": get_audio_url(wav_key) if include_audio_url else None,
        "timestamp": timestamp_dt,
        "date_str": date_str,
        "time_display": time_display,
        "datetime_display": datetime_display,
        "uuid": uuid_val,
        "size_bytes": obj.get("Size", 0),
        "etag": etag,
        "taxa": "Bat" if is_bat else "Bird",
    }


@st.cache_data(ttl=120)
def list_recordings_for_day(s3_folder: str, taxa: str, date_str: str) -> List[Dict]:
    """
    Lists all WAV recordings under <device>/recordings/<bats|birds>/<YYYY>/<M|MM>/<D|DD>/
    for a given device, taxa ('bat' or 'bird'), and date ('YYYY-MM-DD').
    Checks both unpadded and zero-padded date paths and ignores evidence-* directories.
    """
    cfg = load_s3_config()
    bucket = cfg.get("BUCKET_NAME", "yeo")
    is_bat = taxa.lower() == "bat"

    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        year, month, day = dt.year, dt.month, dt.day
    except ValueError:
        return []

    date_variants = list(
        dict.fromkeys([
            f"{year}/{month}/{day}",
            f"{year}/{month:02d}/{day:02d}",
        ])
    )

    s3 = get_s3_client()
    paginator = s3.get_paginator("list_objects_v2")
    base_prefix = _audio_base_prefix(s3_folder, taxa)

    wav_objects: Dict[str, Dict] = {}
    for variant in date_variants:
        prefix = f"{base_prefix}{variant}/"
        try:
            for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
                for obj in page.get("Contents", []):
                    key = obj.get("Key", "")
                    if not key.lower().endswith(".wav") or _is_evidence_path(key):
                        continue
                    wav_objects.setdefault(key, obj)
        except Exception as e:
            print(f"Error listing WAVs under {prefix}: {e}")

    recordings = [
        _build_recording_dict(wav_key, obj, is_bat=is_bat, include_audio_url=True)
        for wav_key, obj in wav_objects.items()
    ]

    recordings.sort(
        key=lambda r: (
            r["timestamp"] if r["timestamp"] else datetime.min.replace(tzinfo=timezone.utc),
            r["filename"],
        )
    )

    return recordings


@st.cache_data(ttl=300)
def list_all_recordings_for_device(s3_folder: str, taxa: str) -> List[Dict]:
    """
    Lists all WAV recordings across all dates for a given device and taxa using
    a single paginated prefix scan (<device>/recordings/<bats|birds>/).
    Presigned audio URLs are resolved lazily on visible page items for speed.
    """
    cfg = load_s3_config()
    bucket = cfg.get("BUCKET_NAME", "yeo")
    is_bat = taxa.lower() == "bat"

    s3 = get_s3_client()
    paginator = s3.get_paginator("list_objects_v2")
    base_prefix = _audio_base_prefix(s3_folder, taxa)

    recordings: List[Dict] = []
    seen_keys = set()
    try:
        for page in paginator.paginate(Bucket=bucket, Prefix=base_prefix):
            for obj in page.get("Contents", []):
                key = obj.get("Key", "")
                if not key.lower().endswith(".wav") or _is_evidence_path(key):
                    continue
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                recordings.append(
                    _build_recording_dict(key, obj, is_bat=is_bat, include_audio_url=False)
                )
    except Exception as e:
        print(f"Error listing all WAVs under {base_prefix}: {e}")

    recordings.sort(
        key=lambda r: (
            r["timestamp"] if r["timestamp"] else datetime.min.replace(tzinfo=timezone.utc),
            r["filename"],
        )
    )

    return recordings


def _count_wavs_under_prefix(bucket: str, prefix: str) -> int:
    """Counts non-evidence WAV files under a single S3 prefix."""
    s3 = get_s3_client()
    paginator = s3.get_paginator("list_objects_v2")
    count = 0
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj.get("Key", "")
            if key.lower().endswith(".wav") and not _is_evidence_path(key):
                count += 1
    return count


@st.cache_data(ttl=900, show_spinner=False)
def count_bucket_recordings() -> Optional[int]:
    """
    Counts all non-evidence WAV recording files across all device folders in the S3 bucket.
    Scans device recording prefixes in parallel and caches the result for 15 minutes.
    """
    cfg = load_s3_config()
    bucket = cfg.get("BUCKET_NAME", "yeo")
    folders = list_available_s3_devices()
    if not folders:
        return 0

    prefixes = [f"{folder}/recordings/" for folder in folders]
    try:
        max_workers = min(8, len(prefixes))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            counts = list(executor.map(lambda p: _count_wavs_under_prefix(bucket, p), prefixes))
        return sum(counts)
    except Exception as e:
        print(f"Error counting S3 bucket recordings: {e}")
        return None
