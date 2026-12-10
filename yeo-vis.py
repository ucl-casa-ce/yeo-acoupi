import hashlib
import hmac
import json
import os
import re
import threading
import time
import uuid
import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import pydeck as pdk
from influxdb_client import InfluxDBClient
from astral import LocationInfo
from astral.sun import sun
from datetime import datetime, timedelta, timezone
import warnings
from recording_explorer import render_recording_explorer
from data_explorer import render_data_explorer
import habitat_config

warnings.simplefilter("ignore")

def natural_sort_key(s):
    """Sort strings with embedded numbers naturally (e.g. unoq-2 before unoq-10)."""
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', str(s))]

# --- DEPLOYED DEVICES SPECIFICATION ---
DEPLOYED_NAMES = {
    # Friendly names
    "UNOQ-13-YV", "UNOQ-14-YV", "UNOQ-15-YV", "UNOQ-17-YV", "UNOQ-18-YV", "UNOQ-19-YV", "UNOQ-20-YV", "UNOQ-21-YV", "UNOQ-22-YV", "UNOQ-23-YV", "UNOQ-24-YV", "UNOQ-25-YV", "UNOQ-29-YV", "UNOQ-30-YV", "UNOQ-31-YV",
    # Hostnames
    "yeo-unoq-13", "yeo-unoq-14", "yeo-unoq-15", "yeo-unoq-17", "yeo-unoq-18", "yeo-unoq-19", "yeo-unoq-20", "yeo-unoq-21", "yeo-unoq-22", "yeo-unoq-23", "yeo-unoq-24", "yeo-unoq-25", "yeo-unoq-29", "yeo-unoq-30", "yeo-unoq-31",
    "unoq-13-yv", "unoq-14-yv", "unoq-15-yv", "unoq-17-yv", "unoq-18-yv", "unoq-19-yv", "unoq-20-yv", "unoq-21-yv", "unoq-22-yv", "unoq-23-yv", "unoq-24-yv", "unoq-25-yv", "unoq-29-yv", "unoq-30-yv", "unoq-31-yv",
    # Legacy names (UNOQ-29-YV, UNOQ-30-YV, UNOQ-31-YV were formerly UNOQ-10-YV, UNOQ-11-YV, UNOQ-12-YV)
    "UNOQ-10-YV", "yeo-unoq-10", "unoq-10-yv",
    "UNOQ-11-YV", "yeo-unoq-11", "unoq-11-yv",
    "UNOQ-12-YV", "yeo-unoq-12", "unoq-12-yv",
    # Hardware MAC addresses
    "14:b5:cd:ea:1a:19", "14:b5:cd:e9:a9:c7", "14:b5:cd:ea:42:3f", "14:b5:cd:ea:c5:4b", "14:b5:cd:ea:08:1b", "14:b5:cd:e9:65:17", "14:b5:cd:ea:22:55", "14:b5:cd:e8:b1:43", "14:b5:cd:e9:f5:eb", "14:b5:cd:e9:66:db", "14:b5:cd:ea:27:27", "14:b5:cd:e9:5c:13", "14:b5:cd:ea:1e:6d", "14:b5:cd:ea:1d:a5", "14:b5:cd:ea:07:9f"
}

# --- DEVICE NAME OVERRIDES / ALIASES ---
# Map MAC addresses or hardware IDs to friendly names shown across the dashboard
DEVICE_NAME_OVERRIDES = {
    # Deployed Devices
    "14:b5:cd:ea:1a:19": "UNOQ-13-YV",
    "yeo-unoq-13": "UNOQ-13-YV",
    "unoq-13-yv": "UNOQ-13-YV",

    "14:b5:cd:e9:a9:c7": "UNOQ-14-YV",
    "yeo-unoq-14": "UNOQ-14-YV",
    "unoq-14-yv": "UNOQ-14-YV",

    "14:b5:cd:ea:42:3f": "UNOQ-15-YV",
    "yeo-unoq-15": "UNOQ-15-YV",
    "unoq-15-yv": "UNOQ-15-YV",

    "14:b5:cd:ea:c5:4b": "UNOQ-17-YV",
    "yeo-unoq-17": "UNOQ-17-YV",
    "unoq-17-yv": "UNOQ-17-YV",

    "14:b5:cd:ea:08:1b": "UNOQ-18-YV",
    "yeo-unoq-18": "UNOQ-18-YV",
    "unoq-18-yv": "UNOQ-18-YV",

    "14:b5:cd:e9:65:17": "UNOQ-19-YV",
    "yeo-unoq-19": "UNOQ-19-YV",
    "unoq-19-yv": "UNOQ-19-YV",

    "14:b5:cd:ea:22:55": "UNOQ-20-YV",
    "yeo-unoq-20": "UNOQ-20-YV",
    "unoq-20-yv": "UNOQ-20-YV",

    "14:b5:cd:e8:b1:43": "UNOQ-21-YV",
    "yeo-unoq-21": "UNOQ-21-YV",
    "unoq-21-yv": "UNOQ-21-YV",

    "14:b5:cd:e9:f5:eb": "UNOQ-22-YV",
    "yeo-unoq-22": "UNOQ-22-YV",
    "unoq-22-yv": "UNOQ-22-YV",

    "14:b5:cd:e9:66:db": "UNOQ-23-YV",
    "yeo-unoq-23": "UNOQ-23-YV",
    "unoq-23-yv": "UNOQ-23-YV",

    "14:b5:cd:ea:27:27": "UNOQ-24-YV",
    "yeo-unoq-24": "UNOQ-24-YV",
    "unoq-24-yv": "UNOQ-24-YV",

    "14:b5:cd:e9:5c:13": "UNOQ-25-YV",
    "yeo-unoq-25": "UNOQ-25-YV",
    "unoq-25-yv": "UNOQ-25-YV",

    "14:b5:cd:ea:1e:6d": "UNOQ-29-YV",
    "UNOQ-10-YV": "UNOQ-29-YV",
    "yeo-unoq-10": "UNOQ-29-YV",
    "unoq-10-yv": "UNOQ-29-YV",
    "UNOQ-29-YV": "UNOQ-29-YV",
    "yeo-unoq-29": "UNOQ-29-YV",
    "unoq-29-yv": "UNOQ-29-YV",

    "14:b5:cd:ea:1d:a5": "UNOQ-30-YV",
    "UNOQ-11-YV": "UNOQ-30-YV",
    "yeo-unoq-11": "UNOQ-30-YV",
    "unoq-11-yv": "UNOQ-30-YV",
    "UNOQ-30-YV": "UNOQ-30-YV",
    "yeo-unoq-30": "UNOQ-30-YV",
    "unoq-30-yv": "UNOQ-30-YV",

    "14:b5:cd:ea:07:9f": "UNOQ-31-YV",
    "UNOQ-12-YV": "UNOQ-31-YV",
    "yeo-unoq-12": "UNOQ-31-YV",
    "unoq-12-yv": "UNOQ-31-YV",
    "UNOQ-31-YV": "UNOQ-31-YV",
    "yeo-unoq-31": "UNOQ-31-YV",
    "unoq-31-yv": "UNOQ-31-YV",

    # Other Test / Lab Devices
    "14:b5:cd:ea:9c:27": "UNOQ-4-allotment-cellular",
    "14:b5:cd:ea:f9:f5": "UNOQ-2-allotment-wifi",
    "14:b5:cd:ea:12:1f": "UNOQ-6-garden-lab",
    "a8-40-41-4a-65-5d-11-3c": "UNOQ-3-garden-lab-LA66",
    "a8:40:41:6a:c9:5d:11:3d": "UNOQ-7-lab-LA66",
    "a8-40-41-cb-86-5d-1a-f1": "UNOQ-23-lab-LA66"
}

# Static fallback metadata for official deployments in case deployment records are pruned from InfluxDB
DEPLOYED_METADATA = {
    "14:b5:cd:ea:1a:19": {"name": "UNOQ-13-YV", "latitude": 51.307991, "longitude": -2.664493, "version": "0.8.0"},
    "14:b5:cd:e9:a9:c7": {"name": "UNOQ-14-YV", "latitude": 51.314801, "longitude": -2.689629, "version": "0.4.0"},
    "14:b5:cd:ea:42:3f": {"name": "UNOQ-15-YV", "latitude": 51.275721, "longitude": -2.69111, "version": "0.8.0"},
    "14:b5:cd:ea:c5:4b": {"name": "UNOQ-17-YV", "latitude": 51.327556, "longitude": -2.708759, "version": "0.8.0"},
    "14:b5:cd:ea:08:1b": {"name": "UNOQ-18-YV", "latitude": 51.317586, "longitude": -2.696953, "version": "0.4.0"},
    "14:b5:cd:e9:65:17": {"name": "UNOQ-19-YV", "latitude": 51.3252009, "longitude": -2.699526, "version": "0.4.0"},
    "14:b5:cd:ea:22:55": {"name": "UNOQ-20-YV", "latitude": 51.311828, "longitude": -2.6726, "version": "0.4.0"},
    "14:b5:cd:e8:b1:43": {"name": "UNOQ-21-YV", "latitude": 51.265968, "longitude": -2.699942, "version": "0.4.0"},
    "14:b5:cd:e9:f5:eb": {"name": "UNOQ-22-YV", "latitude": 51.306259, "longitude": -2.684633, "version": "0.2.0"},
    "14:b5:cd:e9:66:db": {"name": "UNOQ-23-YV", "latitude": 51.310303, "longitude": -2.667686, "version": "0.8.0"},
    "14:b5:cd:ea:27:27": {"name": "UNOQ-24-YV", "latitude": 51.271, "longitude": -2.689, "version": "0.8.0"},
    "14:b5:cd:e9:5c:13": {"name": "UNOQ-25-YV", "latitude": 51.309905, "longitude": -2.67454, "version": "0.8.0"},
    "14:b5:cd:ea:1e:6d": {"name": "UNOQ-29-YV", "latitude": 51.305855, "longitude": -2.671789, "version": "0.4.0"},
    "14:b5:cd:ea:1d:a5": {"name": "UNOQ-30-YV", "latitude": 51.310351, "longitude": -2.682779, "version": "0.4.0"},
    "14:b5:cd:ea:07:9f": {"name": "UNOQ-31-YV", "latitude": 51.330145, "longitude": -2.706942, "version": "0.4.0"},
}

# Explicit coordinate overrides that take precedence over InfluxDB deployment records
COORDINATE_OVERRIDES = {
    "14:b5:cd:ea:c5:4b": (51.327556, -2.708759),  # UNOQ-17-YV
}

def is_deployed(dev_id, deployments_map):
    """Checks if a device ID or friendly name belongs to the deployed set."""
    if dev_id in DEPLOYED_NAMES:
        return True
    if dev_id in deployments_map and deployments_map[dev_id].get("name") in DEPLOYED_NAMES:
        return True
    if dev_id in DEVICE_NAME_OVERRIDES and DEVICE_NAME_OVERRIDES[dev_id] in DEPLOYED_NAMES:
        return True
    return False

# --- CONFIGURATION & SECRETS ---
st.set_page_config(
    page_title="Yeo Acoupi Bioacoustic Dashboard",
    layout="wide",
    initial_sidebar_state="expanded"
)

def get_secret(key):
    """Retrieve configuration secrets with multi-tier fallback."""
    if key in st.secrets:
        return st.secrets[key]
    if f"STREAMLIT_{key}" in os.environ:
        return os.environ[f"STREAMLIT_{key}"]
    if key in os.environ:
        return os.environ[key]
    raise KeyError(f"Could not find secret '{key}' in Streamlit secrets or environment variables.")


def get_optional_secret(key):
    """Retrieve an optional configuration secret, returning None if unset."""
    try:
        val = get_secret(key)
        return str(val) if val is not None else None
    except Exception:
        return None


# Salted PBKDF2-HMAC-SHA256 fallback hash (overridden if APP_PASSWORD is set in env/secrets)
_DEFAULT_AUTH_SALT = "f138b14b5ac297a835b868b941ae29f5"
_DEFAULT_AUTH_HASH = "eec83939db6125404a0743aa9699ccbcdbe9f954fea0b0fda89485e28e07b246"


def _verify_app_password(entered: str) -> bool:
    """Verifies the entered password against APP_PASSWORD secret/env or salted PBKDF2 hash."""
    if not entered:
        return False
    configured = get_optional_secret("APP_PASSWORD")
    if configured:
        return hmac.compare_digest(entered, configured)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        entered.encode("utf-8"),
        bytes.fromhex(_DEFAULT_AUTH_SALT),
        600_000,
    ).hex()
    return hmac.compare_digest(derived, _DEFAULT_AUTH_HASH)


def require_authentication():
    """Blocks access to the dashboard until the user enters the access password."""
    if st.session_state.get("authenticated", False):
        return

    # Hide empty sidebar while unauthenticated
    st.markdown(
        "<style>[data-testid='stSidebar'], [data-testid='collapsedControl'] { display: none; }</style>",
        unsafe_allow_html=True,
    )
    st.markdown("<div style='height: 8vh;'></div>", unsafe_allow_html=True)
    _, col_center, _ = st.columns([1, 1.3, 1])
    with col_center:
        with st.container(border=True):
            st.markdown("### Yeo Valley Bioacoustic Monitoring")
            st.caption("Please enter the access password to view the dashboard.")
            with st.form("login_form", clear_on_submit=False):
                entered_pw = st.text_input("Password", type="password", placeholder="Enter password")
                submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)
            if submitted:
                if _verify_app_password(entered_pw):
                    st.session_state["authenticated"] = True
                    st.rerun()
                else:
                    st.error("Incorrect password. Please try again.")
    st.stop()


require_authentication()

try:
    URL = get_secret("INFLUX_URL")
    TOKEN = get_secret("INFLUX_TOKEN")
    ORG = get_secret("INFLUX_ORG")
    BUCKET = get_secret("INFLUX_BUCKET")
except Exception as err:
    st.error(f"Configuration Error: {err}")
    st.stop()

# Connect to InfluxDB
@st.cache_resource
def get_influx_client(url, token, org):
    return InfluxDBClient(url=url, token=token, org=org, timeout=30000)

client = get_influx_client(URL, TOKEN, ORG)
query_api = client.query_api()

# --- SPECIES REFERENCE DATABASE ---
@st.cache_data
def load_species_database():
    """
    Loads bird and bat reference species lists from CSV files.
    Builds comprehensive lookup dictionaries by numeric species_id, class_name, scientific name, and common name.
    """
    base_dir = os.path.dirname(os.path.abspath(__file__))
    
    bird_paths = [
        os.path.join(base_dir, "data", "yeo_valley_bird_species_list.csv"),
        os.path.join(base_dir, "yeo_valley_bird_species_list.csv"),
        "/Users/dunc/Library/CloudStorage/Dropbox/code/CASA/yeo/src/acoupi_yeo_valley/yeo_valley_bird_species_list.csv"
    ]
    bat_paths = [
        os.path.join(base_dir, "data", "yeo_valley_bat_species_list.csv"),
        os.path.join(base_dir, "yeo_valley_bat_species_list.csv"),
        "/Users/dunc/Library/CloudStorage/Dropbox/code/CASA/yeo/src/acoupi_yeo_valley/yeo_valley_bat_species_list.csv"
    ]
    
    bird_df = None
    for p in bird_paths:
        if os.path.exists(p):
            try:
                bird_df = pd.read_csv(p)
                bird_df["category"] = "Bird"
                break
            except Exception:
                pass
                
    if bird_df is None:
        try:
            url = "https://raw.githubusercontent.com/djdunc/acoupi-yeo-valley/main/src/acoupi_yeo_valley/yeo_valley_bird_species_list.csv"
            bird_df = pd.read_csv(url)
            bird_df["category"] = "Bird"
        except Exception:
            bird_df = pd.DataFrame(columns=["species_id", "class_name", "common_name", "species"])
            bird_df["category"] = "Bird"
            
    bat_df = None
    for p in bat_paths:
        if os.path.exists(p):
            try:
                bat_df = pd.read_csv(p)
                bat_df["category"] = "Bat"
                break
            except Exception:
                pass
                
    if bat_df is None:
        try:
            url = "https://raw.githubusercontent.com/djdunc/acoupi-yeo-valley/main/src/acoupi_yeo_valley/yeo_valley_bat_species_list.csv"
            bat_df = pd.read_csv(url)
            bat_df["category"] = "Bat"
        except Exception:
            bat_df = pd.DataFrame(columns=["species_id", "class_name", "common_name", "species"])
            bat_df["category"] = "Bat"
            
    combined = pd.concat([bird_df, bat_df], ignore_index=True)
    
    id_map = {}
    class_map = {}
    species_map = {}
    common_map = {}
    
    def normalize_str(s):
        if not s:
            return ""
        return str(s).strip().lower().replace("’", "'").replace("-", " ")
    
    for _, row in combined.iterrows():
        sid = str(row.get("species_id", "")).strip()
        cname = str(row.get("common_name", "")).strip()
        sname = str(row.get("species", "")).strip()
        cls = str(row.get("class_name", "")).strip()
        cat = str(row.get("category", "Unknown")).strip()
        
        meta = {
            "common_name": cname if cname else sname if sname else cls,
            "species": sname if sname else cname,
            "class_name": cls,
            "category": cat
        }
        
        if sid:
            id_map[sid] = meta
            try:
                id_map[str(int(float(sid)))] = meta
            except (ValueError, TypeError):
                pass
                
        if cls:
            class_map[cls.lower()] = meta
            class_map[normalize_str(cls)] = meta
            if "_" in cls:
                parts = cls.split("_", 1)
                species_map[parts[0].lower()] = meta
                species_map[normalize_str(parts[0])] = meta
                common_map[parts[1].lower()] = meta
                common_map[normalize_str(parts[1])] = meta
                
        if sname:
            species_map[sname.lower()] = meta
            species_map[normalize_str(sname)] = meta
            
        if cname:
            common_map[cname.lower()] = meta
            common_map[normalize_str(cname)] = meta
            
    return combined, id_map, class_map, species_map, common_map

_, id_map, class_map, species_map, common_map = load_species_database()

def resolve_species(val):
    """
    Translates raw species strings or numeric IDs into common name, scientific name, and category.
    """
    if pd.isna(val) or val is None:
        return {"common_name": "Unknown", "species": "Unknown", "category": "Unknown"}
        
    val_str = str(val).strip()
    if not val_str or val_str.lower() in ("nan", "none", "null", "<na>"):
        return {"common_name": "Unknown", "species": "Unknown", "category": "Unknown"}
        
    # 1. Check numeric ID match (e.g. '83' -> Robin, '220' -> Soprano pipistrelle)
    if val_str in id_map:
        return id_map[val_str]
    try:
        int_key = str(int(float(val_str)))
        if int_key in id_map:
            return id_map[int_key]
    except (ValueError, TypeError):
        pass
        
    val_lower = val_str.lower()
    norm_val = val_lower.replace("’", "'").replace("-", " ")
    
    # 2. Check class name match (e.g. 'barbar' -> Barbastelle)
    if val_lower in class_map:
        return class_map[val_lower]
    if norm_val in class_map:
        return class_map[norm_val]
        
    # 3. Check common name match (e.g. 'Robin' -> European Robin, 'Common pipistrelle')
    if val_lower in common_map:
        return common_map[val_lower]
    if norm_val in common_map:
        return common_map[norm_val]
        
    # 4. Check scientific species name match (e.g. 'pipistrellus pipistrellus' -> Common pipistrelle)
    if val_lower in species_map:
        return species_map[val_lower]
    if norm_val in species_map:
        return species_map[norm_val]
        
    # 5. Check underscore separated class format (e.g. 'Accipiter nisus_Eurasian Sparrowhawk')
    if "_" in val_str:
        parts = val_str.split("_", 1)
        if len(parts) == 2 and parts[1].strip():
            cname = parts[1].strip()
            sname = parts[0].strip()
            # Check if either part matches our database
            if cname.lower() in common_map:
                return common_map[cname.lower()]
            if sname.lower() in species_map:
                return species_map[sname.lower()]
            return {
                "common_name": cname,
                "species": sname,
                "category": "Bird"
            }
            
    # Default fallback for unmapped strings / environmental sounds
    return {
        "common_name": val_str,
        "species": val_str,
        "category": "Other"
    }

# --- DISCOVER KNOWN DEVICES & DEPLOYMENTS ---
def _is_hardware_id(dev_id: str) -> bool:
    """Returns True if dev_id looks like a hardware MAC address or LoRaWAN DevEUI."""
    return bool(re.match(r"^[0-9a-fA-F]{2}([:\-][0-9a-fA-F]{2}){5,7}$", str(dev_id).strip()))

# Map friendly names to their canonical hardware MAC / DevEUI
FRIENDLY_TO_CANONICAL_ID = {}
for _k, _fname in DEVICE_NAME_OVERRIDES.items():
    if _is_hardware_id(_k):
        FRIENDLY_TO_CANONICAL_ID[_fname] = _k
for _k, _meta in DEPLOYED_METADATA.items():
    if _meta.get("name"):
        FRIENDLY_TO_CANONICAL_ID[_meta["name"]] = _k

# Build alias -> canonical ID lookup from static overrides
STATIC_ALIAS_TO_CANONICAL = {}
for _alias, _fname in DEVICE_NAME_OVERRIDES.items():
    _canon = FRIENDLY_TO_CANONICAL_ID.get(_fname, _alias)
    STATIC_ALIAS_TO_CANONICAL[_alias] = _canon
    STATIC_ALIAS_TO_CANONICAL[_alias.lower()] = _canon
    STATIC_ALIAS_TO_CANONICAL[_fname] = _canon
    STATIC_ALIAS_TO_CANONICAL[_fname.lower()] = _canon

@st.cache_data(ttl=120)
def fetch_device_deployments():
    """
    Fetches the mapping of canonical device_id to latest deployment details (name, lat, lon).
    Returns a dict: {device_id: {"name": name, "latitude": lat, "longitude": lon, "version": version}}
    """
    q = f'''
    from(bucket: "{BUCKET}")
      |> range(start: 0)
      |> filter(fn: (r) => r["_measurement"] == "acoupi_deployment")
      |> last()
      |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
    '''
    mapping = {}
    try:
        res = query_api.query_data_frame(q)
        if isinstance(res, list):
            res = pd.concat(res, ignore_index=True) if len(res) > 0 else pd.DataFrame()
        if not res.empty and "device_id" in res.columns:
            if "_time" in res.columns:
                res = res.sort_values("_time", ascending=False)
            for _, row in res.iterrows():
                raw_id = str(row["device_id"]).strip()
                dev_id = STATIC_ALIAS_TO_CANONICAL.get(raw_id, STATIC_ALIAS_TO_CANONICAL.get(raw_id.lower(), raw_id))
                if dev_id not in mapping:
                    mapping[dev_id] = {
                        "name": str(row.get("name", dev_id)).strip(),
                        "latitude": float(row["latitude"]) if pd.notna(row.get("latitude")) else None,
                        "longitude": float(row["longitude"]) if pd.notna(row.get("longitude")) else None,
                        "version": str(row.get("version", "")).strip() if pd.notna(row.get("version")) else None
                    }
    except Exception:
        pass

    # Apply manual device name overrides ONLY to canonical IDs (prevents duplicate alias entries)
    for dev_id, override_name in DEVICE_NAME_OVERRIDES.items():
        canon_id = STATIC_ALIAS_TO_CANONICAL.get(dev_id, dev_id)
        if canon_id != dev_id:
            continue
        if canon_id in mapping:
            if override_name:
                mapping[canon_id]["name"] = override_name
        else:
            mapping[canon_id] = {
                "name": override_name,
                "latitude": None,
                "longitude": None,
                "version": None
            }
        # Fallback coordinates & version if missing from InfluxDB
        if canon_id in DEPLOYED_METADATA:
            if mapping[canon_id].get("latitude") is None:
                mapping[canon_id]["latitude"] = DEPLOYED_METADATA[canon_id]["latitude"]
            if mapping[canon_id].get("longitude") is None:
                mapping[canon_id]["longitude"] = DEPLOYED_METADATA[canon_id]["longitude"]
            if not mapping[canon_id].get("version"):
                mapping[canon_id]["version"] = DEPLOYED_METADATA[canon_id]["version"]
        # Explicit coordinate overrides (supersede InfluxDB values)
        if canon_id in COORDINATE_OVERRIDES:
            mapping[canon_id]["latitude"], mapping[canon_id]["longitude"] = COORDINATE_OVERRIDES[canon_id]

    return mapping

@st.cache_data(ttl=120)
def fetch_known_devices():
    """Fetches unique device identifiers with active data from InfluxDB."""
    q_dev = f'''
    from(bucket: "{BUCKET}")
      |> range(start: -90d)
      |> filter(fn: (r) => r["_measurement"] == "acoupi_detections" or r["_measurement"] == "acoupi_data" or r["_measurement"] == "acoupi_heartbeat" or r["_measurement"] == "acoupi_deployment")
      |> keep(columns: ["device_id"])
      |> group()
      |> distinct(column: "device_id")
    '''
    q_top = f'''
    from(bucket: "{BUCKET}")
      |> range(start: -90d)
      |> filter(fn: (r) => r["_measurement"] == "acoupi_detections" or r["_measurement"] == "acoupi_data" or r["_measurement"] == "acoupi_heartbeat" or r["_measurement"] == "acoupi_deployment")
      |> keep(columns: ["topic"])
      |> group()
      |> distinct(column: "topic")
    '''
    devs = set()
    try:
        res_dev = query_api.query_data_frame(q_dev)
        if isinstance(res_dev, list):
            res_dev = pd.concat(res_dev, ignore_index=True) if len(res_dev) > 0 else pd.DataFrame()
        if not res_dev.empty:
            col = "device_id" if "device_id" in res_dev.columns else ("_value" if "_value" in res_dev.columns else None)
            if col:
                for d in res_dev[col].dropna().unique():
                    d_str = str(d).strip()
                    if d_str:
                        devs.add(d_str)
    except Exception:
        pass

    try:
        res_top = query_api.query_data_frame(q_top)
        if isinstance(res_top, list):
            res_top = pd.concat(res_top, ignore_index=True) if len(res_top) > 0 else pd.DataFrame()
        if not res_top.empty:
            col = "topic" if "topic" in res_top.columns else ("_value" if "_value" in res_top.columns else None)
            if col:
                for t in res_top[col].dropna().unique():
                    t_str = str(t).strip()
                    parts = t_str.split("/")
                    if len(parts) >= 3 and parts[0] == "yeo" and parts[1] == "acoupi":
                        devs.add(parts[2])
                    elif len(parts) >= 2 and parts[0] == "yeo":
                        devs.add(parts[1])
    except Exception:
        pass
        
    cleaned = []
    for d in devs:
        if d.lower() not in ("nan", "none", "null", "unknown", ""):
            cleaned.append(d)
    if cleaned:
        return sorted(cleaned, key=natural_sort_key)
    return ["uno4-cellular", "unoq-2", "unoq-4-cellular", "unoq-bat"]

raw_known_devices = fetch_known_devices()
deployments = fetch_device_deployments()

# Build dynamic alias -> canonical ID lookup including deployment names from InfluxDB
ALIAS_TO_CANONICAL = dict(STATIC_ALIAS_TO_CANONICAL)
for _cid, _info in deployments.items():
    ALIAS_TO_CANONICAL[_cid] = _cid
    ALIAS_TO_CANONICAL[_cid.lower()] = _cid
    _dname = _info.get("name", "")
    if _dname:
        ALIAS_TO_CANONICAL[_dname] = _cid
        ALIAS_TO_CANONICAL[_dname.lower()] = _cid
        # Also map standard hostname patterns (e.g. UNOQ-16-YV -> yeo-unoq-16, unoq-16-yv)
        _m = re.match(r"^t?unoq-(\d+)-yv$", _dname.lower())
        if _m:
            _num = _m.group(1)
            ALIAS_TO_CANONICAL[f"yeo-unoq-{_num}"] = _cid
            ALIAS_TO_CANONICAL[f"unoq-{_num}-yv"] = _cid
            ALIAS_TO_CANONICAL[f"UNOQ-{_num}-YV"] = _cid

def normalize_device_id(dev_id: str) -> str:
    """Resolves any device alias, hostname, or MAC to its single canonical device ID."""
    if not dev_id:
        return "unknown"
    s = str(dev_id).strip()
    if s in ALIAS_TO_CANONICAL:
        return ALIAS_TO_CANONICAL[s]
    if s.lower() in ALIAS_TO_CANONICAL:
        return ALIAS_TO_CANONICAL[s.lower()]
    return s

# Merge and deduplicate known devices to canonical IDs only
known_devices_set = set()
for d in raw_known_devices:
    if d.lower() not in ("nan", "none", "null", "unknown", ""):
        known_devices_set.add(normalize_device_id(d))
for d in deployments.keys():
    if d.lower() not in ("nan", "none", "null", "unknown", ""):
        known_devices_set.add(normalize_device_id(d))
known_devices = sorted(list(known_devices_set), key=natural_sort_key)

# --- SIDEBAR NAVIGATION ---
st.sidebar.markdown("## Devices")
page = st.sidebar.radio(
    "Select:",
    ["Deployed Devices", "Test / Setup Devices", "Recording Explorer", "Data Explorer", "Info + Map"],
    index=0
)

# Determine active devices based on current page
if page == "Deployed Devices":
    active_devices = [d for d in known_devices if is_deployed(d, deployments)]
elif page == "Test / Setup Devices":
    active_devices = [d for d in known_devices if not is_deployed(d, deployments)]
else:
    active_devices = known_devices

# --- SIDEBAR CONTROLS ---
if page not in ["Info + Map", "Recording Explorer", "Data Explorer"]:
    st.sidebar.markdown("## Dashboard Controls")

    # 1. Habitat Filter (Deployed Devices view)
    selected_habitat = "All Habitats"
    if page == "Deployed Devices":
        habitat_options = ["All Habitats"] + habitat_config.HABITAT_ORDER
        current_hab = st.session_state.get("habitat_select_key", "All Habitats")
        hab_idx = habitat_options.index(current_hab) if current_hab in habitat_options else 0
        selected_habitat = st.sidebar.selectbox(
            "Habitat Zone",
            options=habitat_options,
            index=hab_idx,
            key="habitat_select_key",
            help="Filter deployed devices to one of the 5 monitoring habitat zones.",
        )

    # 2. Device Selection Dropdown (Grouped alongside each other by Habitat / Site)
    device_display_options = {}
    display_to_id = {"All Devices": "All Devices"}

    for dev_id in active_devices:
        base_name = deployments[dev_id]["name"] if (dev_id in deployments and deployments[dev_id]["name"]) else dev_id
        if selected_habitat != "All Habitats" and habitat_config.get_habitat(base_name) != selected_habitat:
            continue
        hab_label = habitat_config.format_device_with_habitat(base_name)
        disp_name = f"{hab_label} ({dev_id})" if base_name != dev_id else hab_label
        device_display_options[dev_id] = disp_name
        display_to_id[disp_name] = dev_id

    # Sort active devices by Habitat / Site (1 -> 15) so same-habitat nodes sit together
    sorted_dev_ids = sorted(
        device_display_options.keys(),
        key=lambda d: habitat_config.habitat_sort_key(
            deployments[d]["name"] if (d in deployments and deployments[d].get("name")) else d
        ),
    )
    sorted_display_names = [device_display_options[d] for d in sorted_dev_ids]
    device_options = ["All Devices"] + sorted_display_names

    # Retain previously selected display or default
    current_device_selection = st.session_state.get("device_select_key", "All Devices")
    device_idx = device_options.index(current_device_selection) if current_device_selection in device_options else 0

    selected_display = st.sidebar.selectbox(
        "Device Selection",
        options=device_options,
        index=device_idx,
        key="device_select_key"
    )
    selected_device = display_to_id.get(selected_display, selected_display)

    # 2. Time Window Selector
    time_options = {
        "Last 24 Hours": "-24h",
        "Last 2 Days": "-2d",
        "Last 7 Days": "-7d",
        "Last 14 Days": "-14d",
        "Last 30 Days": "-30d"
    }
    time_labels = list(time_options.keys())

    current_time_selection = st.session_state.get("time_window_key", "Last 7 Days")
    time_idx = time_labels.index(current_time_selection) if current_time_selection in time_labels else 2

    selected_time_label = st.sidebar.selectbox(
        "Time Window",
        options=time_labels,
        index=time_idx,
        key="time_window_key"
    )
    selected_time_val = time_options[selected_time_label]

    # 3. Confidence Threshold
    confidence_threshold = st.sidebar.slider(
        "Confidence Threshold",
        min_value=0.0,
        max_value=1.0,
        value=float(st.session_state.get("conf_threshold_key", 0.50)),
        step=0.05,
        key="conf_threshold_key",
        help="Filter detections below this model confidence score"
    )

    # 4. Taxa / Category Filter
    category_options = ["All Species (Birds & Bats)", "Birds Only", "Bats Only", "All Detections (incl. Other)"]
    current_cat_selection = st.session_state.get("category_filter_key", "All Species (Birds & Bats)")
    cat_idx = category_options.index(current_cat_selection) if current_cat_selection in category_options else 0

    category_filter = st.sidebar.selectbox(
        "Taxa / Category Filter",
        options=category_options,
        index=cat_idx,
        key="category_filter_key"
    )

    # 5. Toggle to hide Spotted Crake (ID 238) false positives
    hide_spotted_crake = st.sidebar.toggle(
        "Hide Spotted Crake (ID 238)",
        value=bool(st.session_state.get("hide_spotted_crake_key", True)),
        key="hide_spotted_crake_key",
        help="Exclude Spotted Crake (Porzana porzana, ID 238) suspected BirdNET false positives from dashboard metrics and charts."
    )

    st.sidebar.divider()
else:
    # Fallback default values for variables to avoid UnboundLocalError when skipping controls
    selected_habitat = "All Habitats"
    selected_device = "All Devices"
    selected_display = "All Devices"
    selected_time_val = "-7d"
    selected_time_label = "Last 7 Days"
    confidence_threshold = 0.50
    category_filter = "All Species (Birds & Bats)"
    hide_spotted_crake = True

# --- HEARTBEAT & SYSTEM TELEMETRY QUERY ---
@st.cache_data(ttl=60)
def fetch_heartbeat_data(time_val="-7d"):
    hb_query = f'''
    from(bucket: "{BUCKET}")
      |> range(start: {time_val})
      |> filter(fn: (r) => r["_measurement"] == "acoupi_heartbeat")
      |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
    '''
    try:
        hb_df = query_api.query_data_frame(hb_query)
        if isinstance(hb_df, list):
            hb_df = pd.concat(hb_df, ignore_index=True) if len(hb_df) > 0 else pd.DataFrame()
        return hb_df
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=60)
def fetch_latest_heartbeat_times():
    """Fetches the most recent heartbeat timestamp (-90d) for every device so offline nodes remain visible."""
    q = f'''
    from(bucket: "{BUCKET}")
      |> range(start: -90d)
      |> filter(fn: (r) => r["_measurement"] == "acoupi_heartbeat")
      |> last()
      |> keep(columns: ["_time", "device_id", "topic"])
    '''
    try:
        res = query_api.query_data_frame(q)
        if isinstance(res, list):
            res = pd.concat(res, ignore_index=True) if len(res) > 0 else pd.DataFrame()
        return res
    except Exception:
        return pd.DataFrame()

hb_df = pd.DataFrame()
latest_hb_all_df = pd.DataFrame()
if page not in ["Info + Map", "Recording Explorer", "Data Explorer"]:
    hb_df = fetch_heartbeat_data(selected_time_val)
    latest_hb_all_df = fetch_latest_heartbeat_times()

# Process Heartbeat Data
active_devices_count = 0

def resolve_device_id(row):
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

if page not in ["Info + Map", "Recording Explorer", "Data Explorer"]:
    if not hb_df.empty:
        hb_df["Device"] = hb_df.apply(resolve_device_id, axis=1)
        hb_df = hb_df[hb_df["Device"].isin(active_devices)]
        
        if not hb_df.empty:
            # Ensure standard telemetry fields exist
            for col in ["shm", "mem_free", "cpu", "mem_used"]:
                if col not in hb_df.columns:
                    hb_df[col] = np.nan

            # Scale/fill compact telemetry fields if present
            if "s" in hb_df.columns:
                hb_df["shm"] = hb_df["shm"].fillna(hb_df["s"] / (1024 * 1024))
            if "m" in hb_df.columns:
                hb_df["mem_free"] = hb_df["mem_free"].fillna(hb_df["m"] / (1024 * 1024))
            if "q" in hb_df.columns:
                hb_df["cpu"] = hb_df["cpu"].fillna(hb_df["q"])
            if "t" in hb_df.columns:
                hb_df["mem_used"] = hb_df["mem_used"].fillna(hb_df["t"])
            
            if "_time" in hb_df.columns:
                hb_df["_time"] = pd.to_datetime(hb_df["_time"], utc=True)

    # Helper to get friendly name for sorting and display
    def get_friendly_name(dev_id):
        if dev_id in deployments and deployments[dev_id].get("name"):
            return deployments[dev_id]["name"]
        return dev_id

    # Build combined last-seen table across the selected window and 90-day history
    hb_time_frames = []
    if not hb_df.empty and "_time" in hb_df.columns and "Device" in hb_df.columns:
        hb_time_frames.append(hb_df[["_time", "Device"]].dropna())
    if not latest_hb_all_df.empty and "_time" in latest_hb_all_df.columns:
        l_df = latest_hb_all_df.copy()
        l_df["Device"] = l_df.apply(resolve_device_id, axis=1)
        l_df = l_df[l_df["Device"].isin(active_devices)]
        if not l_df.empty:
            l_df["_time"] = pd.to_datetime(l_df["_time"], utc=True)
            hb_time_frames.append(l_df[["_time", "Device"]].dropna())

    now_utc = pd.Timestamp.now(tz="UTC")
    st.sidebar.markdown("### Device Status")

    last_seen_by_friendly = {}
    if hb_time_frames:
        combined_hb_times = pd.concat(hb_time_frames, ignore_index=True)
        combined_hb_times["Friendly"] = combined_hb_times["Device"].apply(get_friendly_name)
        latest_per_dev = combined_hb_times.sort_values("_time", ascending=False).groupby("Friendly").first().reset_index()
        for _, r in latest_per_dev.iterrows():
            last_seen_by_friendly[r["Friendly"]] = r["_time"]

    # Ensure all assigned deployed devices are listed on the Deployed Devices view
    if page == "Deployed Devices":
        for meta in DEPLOYED_METADATA.values():
            fname = meta.get("name")
            if fname and fname not in last_seen_by_friendly:
                last_seen_by_friendly[fname] = None
        for entry in habitat_config.SITE_ASSIGNMENTS:
            if entry["unoq"] is not None:
                cname = f"UNOQ-{entry['unoq']}-YV"
                if cname not in last_seen_by_friendly:
                    last_seen_by_friendly[cname] = None
        for dev_id, meta in deployments.items():
            if is_deployed(dev_id, deployments):
                fname = meta.get("name")
                if fname and fname not in last_seen_by_friendly:
                    last_seen_by_friendly[fname] = None

    if last_seen_by_friendly:
        sorted_fnames = sorted(last_seen_by_friendly.keys(), key=habitat_config.habitat_sort_key)
        current_hab_header = None
        for friendly_name in sorted_fnames:
            hab_name = habitat_config.get_habitat(friendly_name, default="Other / Test")
            if page == "Deployed Devices" and selected_habitat != "All Habitats" and hab_name != selected_habitat:
                continue
            if page == "Deployed Devices" and hab_name != current_hab_header:
                current_hab_header = hab_name
                st.sidebar.markdown(f"**{hab_name}**")

            last_seen = last_seen_by_friendly[friendly_name]
            if last_seen is not None and pd.notna(last_seen):
                diff_hours = (now_utc - last_seen).total_seconds() / 3600.0
                if diff_hours <= 2:
                    status_dot = "<span style='color:#16a34a;'>●</span>"
                    status_text = "Online"
                elif diff_hours <= 12:
                    status_dot = "<span style='color:#eab308;'>●</span>"
                    status_text = "Stale"
                else:
                    status_dot = "<span style='color:#dc2626;'>●</span>"
                    status_text = "Offline"
                time_str = last_seen.strftime("%H:%M:%S (%a %d %b)")
            else:
                status_dot = "<span style='color:#dc2626;'>●</span>"
                status_text = "Offline"
                time_str = "No heartbeat recorded"

            site_num = habitat_config.get_site_number(friendly_name)
            site_prefix = f"S{site_num} · " if site_num is not None else ""
            st.sidebar.markdown(
                f"{status_dot} {site_prefix}`{friendly_name}` — {status_text}  \n<small>Last: {time_str}</small>",
                unsafe_allow_html=True
            )
            active_devices_count += 1

        if not hb_df.empty and "_time" in hb_df.columns:
            hb_24h = hb_df[hb_df["_time"] >= (now_utc - pd.Timedelta(hours=24))]
            if not hb_24h.empty:
                spark_df = hb_24h.set_index("_time").resample("1h").size().reset_index(name="Pulses")
                st.sidebar.markdown("**Heartbeats / Hour (24h)**")
                st.sidebar.line_chart(spark_df, x="_time", y="Pulses", height=130)
            else:
                st.sidebar.info("No heartbeat pulses in the last 24h")
    else:
        st.sidebar.warning("No heartbeat data in the selected period")

# --- DETECTIONS QUERY ---
@st.cache_data(ttl=60)
def fetch_detection_data(time_val):
    flux_query = f'''
    from(bucket: "{BUCKET}")
      |> range(start: {time_val})
      |> filter(fn: (r) => r["_measurement"] == "acoupi_detections" or r["_measurement"] == "acoupi_data")
      |> filter(fn: (r) => r["_field"] == "c" or r["_field"] == "confidence" or r["_field"] == "confidence_score" or r["_field"] == "detection_score" or r["_field"] == "value" or r["_field"] == "s" or r["_field"] == "label" or r["_field"] == "species")
      |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
    '''
    try:
        df = query_api.query_data_frame(flux_query)
        if isinstance(df, list):
            df = pd.concat(df, ignore_index=True) if len(df) > 0 else pd.DataFrame()
        return df
    except Exception:
        return pd.DataFrame()

def render_sensor_map(loc_df, key_suffix=""):
    """Renders a Leaflet.js map with Satellite / Street toggle and auto-fit zoom."""
    if loc_df.empty:
        st.info("No active device locations mapped in current view.")
        return

    # Normalize column names for the Leaflet script
    plot_df = loc_df.copy()
    if "Device Name" not in plot_df.columns and "Name" in plot_df.columns:
        plot_df["Device Name"] = plot_df["Name"]
    if "Device ID / MAC" not in plot_df.columns and "Device ID" in plot_df.columns:
        plot_df["Device ID / MAC"] = plot_df["Device ID"]
    if "Habitat" not in plot_df.columns:
        plot_df["Habitat"] = plot_df["Device Name"].apply(lambda n: habitat_config.get_habitat(n, default="Unassigned"))
    if "Site" not in plot_df.columns:
        plot_df["Site"] = plot_df["Device Name"].apply(lambda n: habitat_config.get_site_number(n) or "")

    # Convert to JSON for JS consumption
    markers_json = plot_df[["Device Name", "Device ID / MAC", "Habitat", "Site", "latitude", "longitude"]].to_json(orient="records")

    # Generate Leaflet HTML
    leaflet_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" crossorigin="" />
        <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" crossorigin=""></script>
        <style>
            html, body, #map {{
                width: 100%;
                height: 100%;
                margin: 0;
                padding: 0;
            }}
        </style>
    </head>
    <body>
        <div id="map"></div>
        <script>
            // Initialize map with a fallback center
            var map = L.map('map').setView([51.32, -2.71], 11);

            // Esri World Imagery (Satellite)
            var satellite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
                attribution: 'Tiles &copy; Esri &mdash; Source: Esri, i-cubed, USDA, USGS, AEX, GeoEye, Getmapping, Aerogrid, IGN, IGP, UPR-EGP, and the GIS User Community',
                maxZoom: 19
            }});

            // OpenStreetMap (Streets)
            var streets = L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
                attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
                maxZoom: 19
            }});

            // Default to satellite basemap
            satellite.addTo(map);

            var baseMaps = {{
                "Satellite View": satellite,
                "Standard Map": streets
            }};

            L.control.layers(baseMaps).addTo(map);

            // Load and plot markers
            var markersData = {markers_json};
            var bounds = [];

            markersData.forEach(function(m) {{
                var lat = m.latitude;
                var lon = m.longitude;
                if (lat !== null && lon !== null) {{
                    var marker = L.marker([lat, lon]).addTo(map);
                    var siteStr = m["Site"] ? ("Site " + m["Site"] + " · ") : "";
                    var habStr = m["Habitat"] ? ("<br>Habitat: <b>" + m["Habitat"] + "</b>") : "";
                    var popupContent = "<b>" + siteStr + m["Device Name"] + "</b>" + habStr + "<br>ID: " + m["Device ID / MAC"];
                    marker.bindPopup(popupContent);
                    bounds.push([lat, lon]);
                }}
            }});

            // Use IntersectionObserver to fit bounds once the map container becomes visible in the DOM
            var mapEl = document.getElementById('map');
            var observer = new IntersectionObserver(function(entries) {{
                entries.forEach(function(entry) {{
                    if (entry.isIntersecting) {{
                        map.invalidateSize();
                        if (bounds.length > 0) {{
                            map.fitBounds(bounds, {{ padding: [30, 30] }});
                        }}
                        // Trigger only once on first visibility
                        observer.unobserve(entry.target);
                    }}
                }});
            }}, {{ threshold: 0.1 }});

            observer.observe(mapEl);
        </script>
    </body>
    </html>
    """

    # Render in Streamlit using the HTML component
    st.components.v1.html(leaflet_html, height=500)

# --- IN-MEMORY VISITOR COUNTER & ALL-PAGES MATOMO ANALYTICS ---
@st.cache_resource
def _get_visitor_store():
    return {
        "lock": threading.Lock(),
        "active_sessions": {},
        "daily_views": {},
        "counted_sessions": set(),
    }


def _get_current_session_id() -> str:
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        ctx = get_script_run_ctx()
        if ctx and getattr(ctx, "session_id", None):
            return str(ctx.session_id)
    except Exception:
        pass
    if "_visitor_id" not in st.session_state:
        st.session_state["_visitor_id"] = str(uuid.uuid4())
    return st.session_state["_visitor_id"]


def _get_active_ws_session_count():
    try:
        from streamlit.runtime import Runtime
        if Runtime.exists():
            return len(Runtime.instance()._session_mgr.list_active_sessions())
    except Exception:
        return None
    return None


def record_and_get_visitor_stats():
    """Updates process-wide in-memory session presence and daily view counts (UTC)."""
    store = _get_visitor_store()
    sid = _get_current_session_id()
    now = time.time()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    with store["lock"]:
        store["active_sessions"][sid] = now
        cutoff = now - 300  # 5-minute active fallback window
        stale = [k for k, ts in store["active_sessions"].items() if ts < cutoff]
        for k in stale:
            del store["active_sessions"][k]

        visit_key = (today, sid)
        if visit_key not in store["counted_sessions"]:
            store["counted_sessions"].add(visit_key)
            store["daily_views"][today] = store["daily_views"].get(today, 0) + 1
            # Prune previous days from counted_sessions and keep last 30 days of daily totals
            store["counted_sessions"] = {k for k in store["counted_sessions"] if k[0] == today}
            if len(store["daily_views"]) > 30:
                for old_day in sorted(store["daily_views"].keys())[:-30]:
                    del store["daily_views"][old_day]

        fallback_live = len(store["active_sessions"])
        views_today = store["daily_views"].get(today, 1)

    ws_live = _get_active_ws_session_count()
    live_now = max(ws_live, 1) if ws_live is not None else max(fallback_live, 1)
    return live_now, views_today


def track_matomo_page(page_name: str):
    """Fires a Matomo page view once per tab switch across all pages (Site ID 9)."""
    if st.session_state.get("_matomo_last_page") == page_name:
        return
    st.session_state["_matomo_last_page"] = page_name
    slug = re.sub(r"[^a-z0-9]+", "-", page_name.lower()).strip("-") or "home"
    title_js = json.dumps(f"Yeo Acoupi - {page_name}")
    url_js = json.dumps(f"https://yeo.cetools.org/{slug}")
    matomo_html = f"""
    <script>
        var _paq = window._paq = window._paq || [];
        _paq.push(['setDocumentTitle', {title_js}]);
        _paq.push(['setCustomUrl', {url_js}]);
        _paq.push(['trackPageView']);
        _paq.push(['enableLinkTracking']);
        (function() {{
            var u="https://matomo.cetools.org/";
            _paq.push(['setTrackerUrl', u+'matomo.php']);
            _paq.push(['setSiteId', '9']);
            var d=document, g=d.createElement('script'), s=d.getElementsByTagName('script')[0];
            g.async=true; g.src=u+'matomo.js'; s.parentNode.insertBefore(g,s);
        }})();
    </script>
    """
    st.components.v1.html(matomo_html, height=0)


def render_footer():
    st.sidebar.divider()
    if st.sidebar.button("Log out", use_container_width=True, key="sidebar_logout_btn"):
        st.session_state["authenticated"] = False
        st.rerun()

    live_now, views_today = record_and_get_visitor_stats()
    viewer_word = "viewer" if live_now == 1 else "viewers"
    view_word = "view" if views_today == 1 else "views"
    st.divider()
    st.caption(
        "Page developed by UCL in collaboration with Yeo Valley.  \n"
        "Any errors or issues with this page please contact Duncan Wilson (d.j.wilson@ucl.ac.uk)  \n"
        f"Currently viewing: **{live_now}** {viewer_word} · Today: **{views_today}** {view_word}"
    )


# Track visitor presence + Matomo across all pages
record_and_get_visitor_stats()
track_matomo_page(page)

raw_df = pd.DataFrame()
if page not in ["Info + Map", "Recording Explorer", "Data Explorer"]:
    raw_df = fetch_detection_data(selected_time_val)

# --- ROUTE PAGE CONTENT ---
if page == "Recording Explorer":
    render_recording_explorer(deployments)
    render_footer()
    st.stop()

if page == "Data Explorer":
    render_data_explorer(
        query_api=query_api,
        bucket=BUCKET,
        deployments=deployments,
        normalize_device_id=normalize_device_id,
        is_deployed=is_deployed,
        resolve_species=resolve_species,
        natural_sort_key=natural_sort_key,
    )
    render_footer()
    st.stop()

# --- HEADER TITLE ---
st.title("Yeo Valley Bioacoustic Monitoring")

if page == "Info + Map":
    st.markdown("### About the Project")
    st.markdown("""
    This project monitors bioacoustic activity across the Yeo Valley estate using a network of **15 deployed solar-powered monitoring nodes** (**Acoupi Uno Q**) spanning **5 habitat zones** (*Dairy pasture*, *Permanent pasture*, *Wood pasture*, *Ancient woodland*, and *Arable* — 3 sites per habitat). Each node captures ambient acoustic and ultrasonic recordings in the field, runs edge inference using **BirdNET** (birds) and **BatDetect2** (bats), and streams detection metadata and system telemetry in real-time over Wi-Fi, LoRaWAN, and Cellular networks to a central InfluxDB database, with audio recordings archived to S3 storage.

    The monitoring nodes are classified into two groups:
    * **Deployed Devices**: The 15 officially deployed estate nodes actively recording biodiversity across the 5 habitat zones.
    * **Test / Setup Devices**: Prototype or temporary nodes undergoing testing, calibration, or setup before field installation.
    """)

    # Generate Map and List of Deployed Devices grouped by Habitat
    loc_data = []
    loc_by_name = {}
    for dev_id, info in deployments.items():
        if is_deployed(dev_id, deployments):
            if info["latitude"] is not None and info["longitude"] is not None:
                hab = habitat_config.get_habitat(info["name"], default="Unassigned")
                site_num = habitat_config.get_site_number(info["name"])
                rec = {
                    "Site": site_num,
                    "Device Name": info["name"],
                    "Habitat": hab,
                    "Device ID / MAC": dev_id,
                    "latitude": info["latitude"],
                    "longitude": info["longitude"],
                    "Firmware Version": info["version"] or "Unknown",
                }
                loc_data.append(rec)
                loc_by_name[info["name"]] = rec

    if loc_data:
        loc_data.sort(key=lambda x: habitat_config.habitat_sort_key(x["Device Name"]))
        st.markdown("### Deployed Device Locations")
        loc_df = pd.DataFrame(loc_data)
        render_sensor_map(loc_df, key_suffix="info_map")

    # 15-Site / 5-Habitat Deployment Overview Table
    st.markdown("### 15-Site Habitat Deployment Plan")
    plan_rows = []
    for entry in habitat_config.SITE_ASSIGNMENTS:
        unoq_num = entry["unoq"]
        dev_name = f"UNOQ-{unoq_num}-YV" if unoq_num is not None else "Pending deployment"
        has_meta = dev_name in loc_by_name
        plan_rows.append({
            "Site": entry["site"],
            "UNOQ": str(unoq_num) if unoq_num is not None else "TBD",
            "Device Node": dev_name,
            "Habitat": entry["habitat"],
            "Status": "Deployed" if (unoq_num is not None and has_meta) else ("Assigned" if unoq_num is not None else "Planned"),
        })
    st.dataframe(pd.DataFrame(plan_rows), use_container_width=True, hide_index=True)

    # Deployed Nodes Details grouped side-by-side (3 cards per Habitat zone)
    st.markdown("### Deployed Nodes by Habitat Zone")
    for habitat in habitat_config.HABITAT_ORDER:
        hab_sites = [s for s in habitat_config.SITE_ASSIGNMENTS if s["habitat"] == habitat]
        st.markdown(f"#### {habitat}")
        cols = st.columns(3)
        for col_idx, site_entry in enumerate(hab_sites):
            with cols[col_idx]:
                unoq_num = site_entry["unoq"]
                site_no = site_entry["site"]
                if unoq_num is None:
                    with st.container(border=True):
                        st.markdown(f"**Site {site_no} · Pending UNOQ**")
                        st.caption(f"Habitat: **{habitat}**  \n*(Node not yet deployed)*")
                    continue

                dev_name = f"UNOQ-{unoq_num}-YV"
                row = loc_by_name.get(dev_name)
                with st.container(border=True):
                    st.markdown(f"**Site {site_no} · {dev_name}**")
                    img_filename = f"{dev_name}.jpeg"
                    img_path = os.path.join(os.path.dirname(__file__), "data", "assets", "img", img_filename)
                    if os.path.exists(img_path):
                        st.image(img_path, width="stretch")
                    else:
                        st.caption("*(No deployment image available)*")

                    if row:
                        maps_url = f"https://www.google.com/maps/search/?api=1&query={row['latitude']},{row['longitude']}"
                        st.markdown(
                            f"**Habitat:** {habitat}  \n"
                            f"**MAC Address:** `{row['Device ID / MAC']}`  \n"
                            f"**Firmware:** `{row['Firmware Version']}`  \n"
                            f"**Coordinates:** [{row['latitude']:.5f}, {row['longitude']:.5f}]({maps_url})"
                        )
                    else:
                        st.markdown(f"**Habitat:** {habitat}  \n*(Awaiting InfluxDB deployment metadata)*")

    render_footer()
    st.stop()

else:
    st.markdown("Real-time bioacoustic detection & telemetry dashboard powered by **Acoupi Uno Q** & **InfluxDB**.")

# --- DATA PROCESSING & RESOLUTION ---
df = pd.DataFrame()
has_raw_data = False

if not raw_df.empty:
    df = raw_df.copy()
    
    # 1. Format Time
    if "_time" in df.columns:
        df["Time"] = pd.to_datetime(df["_time"])
    elif "Time" in df.columns:
        df["Time"] = pd.to_datetime(df["Time"])
    else:
        df["Time"] = pd.NaT

    df = df.dropna(subset=["Time"])

    # 2. Extract Device & Habitat
    df["Device"] = df.apply(resolve_device_id, axis=1)
    df = df[df["Device"].isin(active_devices)]
    df["Device_Name"] = df["Device"].apply(
        lambda d: deployments[d]["name"] if d in deployments and deployments[d]["name"] else d
    )
    df["Habitat"] = df["Device_Name"].apply(lambda n: habitat_config.get_habitat(n, default="Unassigned"))
    df["Device_Friendly"] = df.apply(
        lambda r: (
            f"{habitat_config.format_device_with_habitat(r['Device_Name'])} ({r['Device']})"
            if r["Device_Name"] != r["Device"]
            else habitat_config.format_device_with_habitat(r["Device_Name"])
        ),
        axis=1,
    )

    # 3. Extract Confidence Score
    confidence_series = pd.Series(index=df.index, dtype="float64")
    for col in ["c", "confidence", "confidence_score", "detection_score"]:
        if col in df.columns:
            confidence_series = confidence_series.fillna(pd.to_numeric(df[col], errors="coerce"))
    df["Confidence"] = confidence_series

    # 4. Extract and Resolve Species Identity
    species_raw = pd.Series(index=df.index, dtype="object")
    for col in ["s", "label", "species", "value"]:
        if col in df.columns:
            valid_vals = df[col].astype(str).replace({"nan": None, "None": None, "": None, "<NA>": None})
            species_raw = species_raw.fillna(valid_vals)

    resolved_meta = [resolve_species(v) for v in species_raw]
    df["Common_Name"] = [m["common_name"] for m in resolved_meta]
    df["Scientific_Name"] = [m["species"] for m in resolved_meta]
    df["Category"] = [m["category"] for m in resolved_meta]

    # Drop records missing confidence or common name
    df = df.dropna(subset=["Confidence", "Common_Name"])
    if not df.empty:
        has_raw_data = True

# 5. Apply Habitat & Device Filters
if has_raw_data and selected_habitat != "All Habitats":
    df = df[df["Habitat"] == selected_habitat]

if has_raw_data and selected_device != "All Devices":
    match_mask = (df["Device"] == selected_device)
    if "device_id" in df.columns:
        match_mask = match_mask | (df["device_id"].astype(str) == selected_device)
    if "topic" in df.columns:
        match_mask = match_mask | (df["topic"].astype(str).str.contains(selected_device, na=False))
    if "Device_Friendly" in df.columns:
        match_mask = match_mask | (df["Device_Friendly"] == selected_display)
    df = df[match_mask]

# 6. Apply Taxa Filter
if has_raw_data:
    if category_filter == "Birds Only":
        df = df[df["Category"] == "Bird"]
    elif category_filter == "Bats Only":
        df = df[df["Category"] == "Bat"]
    elif category_filter == "All Species (Birds & Bats)":
        df = df[df["Category"].isin(["Bird", "Bat"])]

    # Exclude Spotted Crake (ID 238 / Porzana porzana) when toggle is active
    if hide_spotted_crake and not df.empty:
        crake_mask = (
            (df["Common_Name"].str.lower() == "spotted crake") |
            (df["Scientific_Name"].str.lower() == "porzana porzana")
        )
        df = df[~crake_mask]

# 7. Apply Confidence Threshold Filter
high_conf_df = df[df["Confidence"] >= confidence_threshold] if not df.empty else pd.DataFrame()

# --- KPI METRICS ROW ---
col_m1, col_m2, col_m3, col_m4, col_m5 = st.columns(5)

total_detections = len(high_conf_df)
unique_species = high_conf_df["Common_Name"].nunique() if not high_conf_df.empty else 0
top_species = high_conf_df["Common_Name"].mode().iloc[0] if not high_conf_df.empty else "None"
avg_confidence = f"{high_conf_df['Confidence'].mean():.1%}" if not high_conf_df.empty else "N/A"
reporting_nodes = df["Device"].nunique() if not df.empty else 0

col_m1.metric("High-Conf Detections", f"{total_detections:,}")
col_m2.metric("Species Identified", f"{unique_species}")
col_m3.metric("Top Species", f"{top_species}")
col_m4.metric("Avg Confidence", f"{avg_confidence}")
col_m5.metric("Active Nodes", f"{reporting_nodes}")

st.divider()

if not has_raw_data:
    st.warning(f"No acoustic detection data found for the selected time range ({selected_time_label}).")
elif high_conf_df.empty:
    st.info(
        f"No detections match the current selection: **{selected_display}** | **{category_filter}** | Confidence ≥ **{confidence_threshold:.2f}**. "
        "Try lowering the confidence threshold or selecting 'All Devices' / 'All Species'."
    )
else:
    # --- TIMELINE VISUALIZATION (FULL WIDTH) ---
    st.subheader(f"Species Activity Timeline (Confidence ≥ {confidence_threshold:.2f})")

    # Limit to top 15 species for timeline visual clarity
    top_timeline_species = high_conf_df["Common_Name"].value_counts().nlargest(15).index.tolist()
    plot_df = high_conf_df[high_conf_df["Common_Name"].isin(top_timeline_species)].copy()

    species_order = plot_df["Common_Name"].value_counts().index.tolist()

    fig_timeline = px.scatter(
        plot_df,
        x="Time",
        y="Common_Name",
        color="Category",
        size="Confidence",
        size_max=9,
        opacity=0.8,
        category_orders={"Common_Name": species_order},
        color_discrete_map={"Bird": "#2b8a3e", "Bat": "#5f3dc4", "Other": "#868e96"},
        hover_data={
            "Time": "|%Y-%m-%d %H:%M:%S",
            "Common_Name": True,
            "Scientific_Name": True,
            "Confidence": ":.2f",
            "Device_Friendly": True,
            "Habitat": True,
            "Category": True
        },
        labels={"Device_Friendly": "Device"},
        template="plotly_white",
        height=420
    )

    # Solar Calculations for selected device or Yeo Valley
    loc_lat, loc_lon = 51.32, -2.71
    loc_name = "Yeo Valley"
    if selected_device != "All Devices" and selected_device in deployments:
        dev_info = deployments[selected_device]
        if dev_info["latitude"] is not None and dev_info["longitude"] is not None:
            loc_lat = dev_info["latitude"]
            loc_lon = dev_info["longitude"]
            loc_name = dev_info["name"]

    loc = LocationInfo(loc_name, "UK", "Europe/London", loc_lat, loc_lon)
    min_date = plot_df["Time"].min().date() - timedelta(days=1)
    max_date = plot_df["Time"].max().date() + timedelta(days=1)

    curr_date = min_date
    while curr_date <= max_date:
        try:
            s_curr = sun(loc.observer, date=curr_date)
            s_next = sun(loc.observer, date=curr_date + timedelta(days=1))
            kwargs = {
                "x0": s_curr["sunset"],
                "x1": s_next["sunrise"],
                "fillcolor": "rgba(30, 41, 59, 0.08)",
                "opacity": 1,
                "layer": "below",
                "line_width": 0,
            }
            if curr_date == min_date + timedelta(days=1):
                kwargs["annotation_text"] = "Night"
                kwargs["annotation_position"] = "top left"
            fig_timeline.add_vrect(**kwargs)
        except Exception:
            pass
        curr_date += timedelta(days=1)

    x_min = plot_df["Time"].min() - pd.Timedelta(hours=1)
    x_max = plot_df["Time"].max() + pd.Timedelta(hours=1)
    fig_timeline.update_xaxes(range=[x_min, x_max], title="Timestamp (UTC)")
    fig_timeline.update_yaxes(title="Common Name")
    fig_timeline.update_layout(
        margin=dict(l=0, r=0, t=20, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
    )

    st.plotly_chart(fig_timeline, use_container_width=True, key="fig_timeline")

    st.divider()

    # --- SPECIES LEADERBOARD (FULL PANEL WIDTH) ---
    st.subheader("Species Leaderboard")
    leaderboard = high_conf_df.groupby(["Common_Name", "Scientific_Name", "Category"]).agg(
        Count=("Common_Name", "count"),
        Max_Confidence=("Confidence", "max"),
        Avg_Confidence=("Confidence", "mean")
    ).sort_values(by="Count", ascending=False).reset_index()

    leaderboard["Max_Confidence"] = leaderboard["Max_Confidence"].apply(lambda x: f"{x:.2f}")
    leaderboard["Avg_Confidence"] = leaderboard["Avg_Confidence"].apply(lambda x: f"{x:.2f}")

    st.dataframe(
        leaderboard,
        column_config={
            "Common_Name": st.column_config.TextColumn("Common Name", width="medium"),
            "Category": st.column_config.TextColumn("Category", width="small"),
            "Scientific_Name": st.column_config.TextColumn("Scientific Name", width="medium"),
            "Count": st.column_config.ProgressColumn(
                "Detections",
                format="%d",
                min_value=0,
                max_value=int(leaderboard["Count"].max()) if not leaderboard.empty else 100
            ),
            "Max_Confidence": st.column_config.TextColumn("Max Conf", width="small"),
            "Avg_Confidence": st.column_config.TextColumn("Avg Conf", width="small"),
        },
        hide_index=True,
        use_container_width=True,
        height=400
    )

    st.divider()

    # --- DIURNAL & NOCTURNAL ACTIVITY PROFILE (FULL PANEL WIDTH) ---
    st.subheader("Diurnal & Nocturnal Activity Profile (24-Hour Distribution)")
    dist_df = high_conf_df.copy()
    dist_df["Hour"] = dist_df["Time"].dt.hour

    hourly_counts = dist_df.groupby(["Hour", "Category"]).size().reset_index(name="Count")

    # Ensure all 24 hours (0-23) are represented
    all_hours_df = pd.DataFrame({"Hour": list(range(24))})
    categories_present = hourly_counts["Category"].unique() if not hourly_counts.empty else ["Bird", "Bat"]
    full_grid = []
    for h in range(24):
        for cat in categories_present:
            full_grid.append({"Hour": h, "Category": cat})
    full_grid_df = pd.DataFrame(full_grid)
    hourly_merged = pd.merge(full_grid_df, hourly_counts, on=["Hour", "Category"], how="left").fillna(0)

    fig_hourly = px.bar(
        hourly_merged,
        x="Hour",
        y="Count",
        color="Category",
        color_discrete_map={"Bird": "#2b8a3e", "Bat": "#5f3dc4", "Other": "#868e96"},
        barmode="stack",
        template="plotly_white",
        labels={"Hour": "Hour of Day (00:00 - 23:00 UTC)", "Count": "Detections Count"},
        height=400
    )
    fig_hourly.update_layout(
        margin=dict(l=0, r=0, t=20, b=10),
        xaxis=dict(tickmode="linear", tick0=0, dtick=1),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
    )
    st.plotly_chart(fig_hourly, use_container_width=True, key="fig_hourly")

    st.divider()

# --- RECENT DETECTIONS, TELEMETRY & HEATMAP TABS ---
tab_recent, tab_telemetry, tab_heatmap, tab_map, tab_species_ref = st.tabs([
    "Recent Detections Feed",
    "Hardware & System Telemetry",
    "Operational Activity Heatmaps",
    "Map View",
    "Species Reference List"
])

with tab_recent:
    st.subheader("Latest Recorded Detections")
    if not high_conf_df.empty:
        recent = high_conf_df.sort_values("Time", ascending=False).head(50)[
            ["Time", "Device_Name", "Habitat", "Common_Name", "Scientific_Name", "Category", "Confidence"]
        ].copy()
        
        recent["Formatted_Time"] = recent["Time"].dt.strftime("%Y-%m-%d %H:%M:%S")
        recent_display = recent[["Formatted_Time", "Device_Name", "Habitat", "Common_Name", "Scientific_Name", "Category", "Confidence"]]
        
        st.dataframe(
            recent_display,
            column_config={
                "Formatted_Time": st.column_config.TextColumn("Timestamp (UTC)"),
                "Device_Name": st.column_config.TextColumn("Device Node"),
                "Habitat": st.column_config.TextColumn("Habitat"),
                "Common_Name": st.column_config.TextColumn("Common Name"),
                "Scientific_Name": st.column_config.TextColumn("Scientific Name"),
                "Category": st.column_config.TextColumn("Category"),
                "Confidence": st.column_config.NumberColumn("Confidence", format="%.2f")
            },
            hide_index=True,
            use_container_width=True,
            height=350
        )
    else:
        st.info("No high-confidence detections recorded for the selected filters.")

with tab_telemetry:
    st.subheader("Hardware Telemetry (Cellular & Wi-Fi Nodes)")

    if not hb_df.empty and ("cpu" in hb_df.columns or "mem_free" in hb_df.columns or "shm" in hb_df.columns):
        telemetry_df = hb_df.dropna(subset=["_time"]).copy()
        t_cols = [c for c in ["cpu", "mem_free", "mem_used", "shm"] if c in telemetry_df.columns]
        valid_telemetry = telemetry_df.dropna(subset=t_cols, how="all")
        
        if not valid_telemetry.empty:
            valid_telemetry["Device_Friendly"] = valid_telemetry["Device"].apply(
                lambda d: f"{deployments[d]['name']} ({d})" if d in deployments and deployments[d]["name"] else d
            )
            
            # Filter telemetry charts by selected device if specific device selected
            tel_plot_df = valid_telemetry
            if selected_device != "All Devices" and "Device" in valid_telemetry.columns:
                specific_tel = valid_telemetry[valid_telemetry["Device"] == selected_device]
                if not specific_tel.empty:
                    tel_plot_df = specific_tel
            
            # Reusable legend and layout settings for full-width telemetry charts
            tel_legend_layout = dict(
                orientation="h",
                yanchor="top",
                y=-0.22,
                xanchor="center",
                x=0.5,
                title=None
            )
            
            if "cpu" in tel_plot_df.columns:
                fig_cpu = px.line(
                    tel_plot_df,
                    x="_time",
                    y="cpu",
                    color="Device_Friendly",
                    title="CPU Utilization (%)",
                    template="plotly_white",
                    labels={"_time": "Time (UTC)", "cpu": "CPU %", "Device_Friendly": "Device"},
                    height=350
                )
                fig_cpu.update_layout(
                    margin=dict(l=10, r=10, t=40, b=60),
                    legend=tel_legend_layout,
                    hovermode="x unified"
                )
                st.plotly_chart(fig_cpu, use_container_width=True, key="fig_cpu")
                
            if "mem_free" in tel_plot_df.columns:
                fig_mem = px.line(
                    tel_plot_df,
                    x="_time",
                    y="mem_free",
                    color="Device_Friendly",
                    title="Free Memory (MB)",
                    template="plotly_white",
                    labels={"_time": "Time (UTC)", "mem_free": "RAM Free (MB)", "Device_Friendly": "Device"},
                    height=350
                )
                fig_mem.update_layout(
                    margin=dict(l=10, r=10, t=40, b=60),
                    legend=tel_legend_layout,
                    hovermode="x unified"
                )
                fig_mem.update_yaxes(rangemode="tozero")
                st.plotly_chart(fig_mem, use_container_width=True, key="fig_mem")
                
            if "shm" in tel_plot_df.columns:
                fig_shm = px.line(
                    tel_plot_df,
                    x="_time",
                    y="shm",
                    color="Device_Friendly",
                    title="RAM Disk (/run/shm) Space (MB)",
                    template="plotly_white",
                    labels={"_time": "Time (UTC)", "shm": "SHM Available (MB)", "Device_Friendly": "Device"},
                    height=350
                )
                fig_shm.update_layout(
                    margin=dict(l=10, r=10, t=40, b=60),
                    legend=tel_legend_layout,
                    hovermode="x unified"
                )
                st.plotly_chart(fig_shm, use_container_width=True, key="fig_shm")
        else:
            st.info("No numerical telemetry (CPU/Memory/SHM) reported in current window.")
    else:
        st.info("Telemetry data (CPU/RAM/SHM) is available when cellular nodes report heartbeats.")

with tab_heatmap:
    st.subheader("Device Operational Activity Heatmaps (24h Diurnal Grid)")
    st.markdown("""
    This view maps hourly reporting activity across each calendar day to reveal operational patterns (e.g. duty cycles, battery/solar schedules, or cellular transmission windows).
    * **Green (Online / Reporting)**: The device successfully transmitted at least one telemetry or detection payload in that UTC hour.
    * **Red (Offline / Silent)**: No transmissions recorded during that elapsed hour.
    """)

    # Consolidate all activity events (Full Heartbeats + All Raw Detections)
    # This captures ANY transmission received by InfluxDB, regardless of confidence or taxa filters
    activity_frames = []
    if not hb_df.empty and "_time" in hb_df.columns and "Device" in hb_df.columns:
        valid_hb = hb_df.dropna(subset=["_time", "Device"])[["_time", "Device"]].rename(columns={"_time": "Time"})
        activity_frames.append(valid_hb)
    if not raw_df.empty and ("_time" in raw_df.columns or "Time" in raw_df.columns):
        raw_act = raw_df.copy()
        raw_act["Time"] = pd.to_datetime(raw_act["_time"] if "_time" in raw_act.columns else raw_act["Time"], utc=True)
        raw_act["Device"] = raw_act.apply(resolve_device_id, axis=1)
        valid_det = raw_act.dropna(subset=["Time", "Device"])[["Time", "Device"]]
        activity_frames.append(valid_det)

    if activity_frames:
        combined_act = pd.concat(activity_frames, ignore_index=True)
        combined_act["Time"] = pd.to_datetime(combined_act["Time"], utc=True)
    else:
        combined_act = pd.DataFrame(columns=["Time", "Device"])

    # Determine date range based on selected time window
    time_days_map = {
        "-24h": 1,
        "-2d": 2,
        "-7d": 7,
        "-14d": 14,
        "-30d": 30
    }
    num_days = time_days_map.get(selected_time_val, 7)
    now_utc = pd.Timestamp.now(tz="UTC")
    end_date = now_utc.date()
    start_date = (now_utc - pd.Timedelta(days=num_days - 1)).date()

    date_list = [start_date + timedelta(days=i) for i in range((end_date - start_date).days + 1)]
    date_labels = [d.strftime("%a %d %b") for d in date_list]
    hour_labels = [f"{h:02d}:00" for h in range(24)]

    # Determine list of devices to render (grouped alongside each other by Habitat / Site)
    if selected_device != "All Devices":
        devices_to_render = [selected_device]
    else:
        filtered_active = [
            d for d in active_devices
            if selected_habitat == "All Habitats"
            or habitat_config.get_habitat(deployments[d]["name"] if d in deployments and deployments[d].get("name") else d) == selected_habitat
        ]
        devices_to_render = sorted(
            filtered_active,
            key=lambda d: habitat_config.habitat_sort_key(deployments[d]["name"] if d in deployments and deployments[d].get("name") else d)
        )

    if not devices_to_render:
        st.info("No active devices found in the current view.")
    else:
        if len(devices_to_render) > 1:
            disp_names_map = {
                d: (
                    f"{habitat_config.format_device_with_habitat(deployments[d]['name'])} ({d})"
                    if d in deployments and deployments[d].get("name")
                    else d
                )
                for d in devices_to_render
            }
            hm_mode = st.radio(
                "Heatmap Display Mode:",
                ["Show All Active Devices", "Select Specific Device"],
                horizontal=True,
                key="hm_display_mode_key"
            )
            if hm_mode == "Select Specific Device":
                selected_hm_disp = st.selectbox(
                    "Choose device for heatmap:",
                    options=[disp_names_map[d] for d in devices_to_render],
                    key="hm_device_select_key"
                )
                inv_map = {v: k for k, v in disp_names_map.items()}
                devices_to_render = [inv_map.get(selected_hm_disp, selected_hm_disp)]

        compact_date_labels = [d.strftime("%d %b") for d in date_list]

        for idx_dev, dev_id in enumerate(devices_to_render):
            friendly_name = deployments[dev_id]["name"] if dev_id in deployments and deployments[dev_id].get("name") else dev_id
            site_info = habitat_config.get_site_info(friendly_name)

            dev_act = combined_act[combined_act["Device"] == dev_id]
            if not dev_act.empty:
                dev_act_copy = dev_act.copy()
                dev_act_copy["Date"] = dev_act_copy["Time"].dt.date
                dev_act_copy["Hour"] = dev_act_copy["Time"].dt.hour
                counts_map = dev_act_copy.groupby(["Date", "Hour"]).size()
            else:
                counts_map = pd.Series(dtype="int64")

            z_matrix = []
            text_matrix = []
            elapsed_hours = 0
            online_hours = 0

            for h in range(24):
                z_row = []
                text_row = []
                for d in date_list:
                    # Check if this cell is in the future
                    is_future = (d > end_date) or (d == end_date and h > now_utc.hour)
                    if is_future:
                        z_row.append(None)
                        text_row.append(f"Future ({d.strftime('%a %d %b')}, {h:02d}:00 UTC)<br>Not yet elapsed")
                    else:
                        elapsed_hours += 1
                        msg_count = counts_map.get((d, h), 0)
                        if msg_count > 0:
                            online_hours += 1
                            z_row.append(1)
                            text_row.append(f"<b>Online</b><br>{d.strftime('%a %d %b %Y')} @ {h:02d}:00 UTC<br>{msg_count} payload(s) received")
                        else:
                            z_row.append(0)
                            text_row.append(f"<b>Offline</b><br>{d.strftime('%a %d %b %Y')} @ {h:02d}:00 UTC<br>No transmissions received")
                z_matrix.append(z_row)
                text_matrix.append(text_row)

            uptime_pct = (online_hours / elapsed_hours * 100.0) if elapsed_hours > 0 else 0.0
            uptime_color = "#2f9e44" if uptime_pct >= 80 else ("#f08c00" if uptime_pct >= 40 else "#e03131")

            col_info, col_hm = st.columns([1.3, 4.7], vertical_alignment="center")
            with col_info:
                hab_sub_html = (
                    f"<div style='font-size: 0.78rem; color: #334155; font-weight: 500;'>Site {site_info['site']} · {site_info['habitat']}</div>"
                    if site_info else ""
                )
                sub_id_html = (
                    f"<div style='font-size: 0.75rem; color: #64748b; font-family: monospace;'>{dev_id}</div>"
                    if friendly_name != dev_id else ""
                )
                st.markdown(
                    f"<div style='line-height: 1.35;'>"
                    f"  <div style='font-size: 0.98rem; font-weight: 700;'>{friendly_name}</div>"
                    f"  {hab_sub_html}"
                    f"  {sub_id_html}"
                    f"  <div style='margin-top: 6px; font-size: 1.15rem; font-weight: 700; color: {uptime_color};'>{uptime_pct:.1f}% <span style='font-size: 0.78rem; font-weight: 500; color: #475569;'>uptime</span></div>"
                    f"  <div style='font-size: 0.78rem; color: #475569;'>{online_hours} / {elapsed_hours} active hrs ({num_days}d)</div>"
                    f"</div>",
                    unsafe_allow_html=True
                )

            with col_hm:
                fig_hm = go.Figure(
                    data=go.Heatmap(
                        z=z_matrix,
                        x=compact_date_labels,
                        y=hour_labels,
                        colorscale=[
                            [0.0, "#e03131"],   # Red for Offline (0)
                            [0.5, "#e03131"],
                            [0.5, "#2f9e44"],   # Green for Online (1)
                            [1.0, "#2f9e44"]
                        ],
                        zmin=0,
                        zmax=1,
                        xgap=2,
                        ygap=1,
                        showscale=False,
                        text=text_matrix,
                        hoverinfo="text"
                    )
                )

                # ~4px cell + 1px gap per hour (24 * 5px = 120px plot area)
                fig_hm.update_layout(
                    xaxis=dict(
                        type="category",
                        tickangle=0 if num_days <= 10 else -35,
                        tickfont=dict(size=9),
                        fixedrange=True,
                    ),
                    yaxis=dict(
                        tickmode="array",
                        tickvals=["00:00", "06:00", "12:00", "18:00", "23:00"],
                        tickfont=dict(size=9),
                        autorange="reversed",
                        fixedrange=True,
                    ),
                    margin=dict(l=38, r=8, t=4, b=28 if num_days <= 10 else 36),
                    height=152 if num_days <= 10 else 160,
                    template="plotly_white"
                )

                st.plotly_chart(
                    fig_hm,
                    use_container_width=True,
                    config={"displayModeBar": False},
                    key=f"fig_hm_{dev_id}"
                )

            if idx_dev < len(devices_to_render) - 1:
                st.markdown("<hr style='margin: 4px 0 8px 0; border: none; border-top: 1px solid #e2e8f0;'>", unsafe_allow_html=True)

with tab_map:
    st.subheader("Active Node Locations")
    loc_data = []
    for dev_id, info in deployments.items():
        if dev_id in active_devices:
            if info["latitude"] is not None and info["longitude"] is not None:
                loc_data.append({
                    "Device ID": dev_id,
                    "Name": info["name"],
                    "Version": info["version"],
                    "latitude": info["latitude"],
                    "longitude": info["longitude"]
                })
    if loc_data:
        loc_data.sort(key=lambda x: habitat_config.habitat_sort_key(x["Name"]))
        loc_df = pd.DataFrame(loc_data)
        render_sensor_map(loc_df, key_suffix="tab_map")
    else:
        st.info("No active device locations mapped in current view.")

with tab_species_ref:
    st.subheader("Reference Taxa Catalog")
    st.caption("Mapped species database containing 208 British birds and 17 British bat species.")
    species_catalog, _, _, _, _ = load_species_database()
    st.dataframe(
        species_catalog[["species_id", "category", "common_name", "species", "class_name"]],
        column_config={
            "species_id": st.column_config.NumberColumn("Numeric ID", format="%d"),
            "category": st.column_config.TextColumn("Category"),
            "common_name": st.column_config.TextColumn("Common Name"),
            "species": st.column_config.TextColumn("Scientific Name"),
            "class_name": st.column_config.TextColumn("Class Identifier")
        },
        hide_index=True,
        use_container_width=True,
        height=350
    )

render_footer()