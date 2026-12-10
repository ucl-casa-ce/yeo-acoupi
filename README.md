# Yeo Valley Bioacoustic Data Visualisation (`yeo-acoupi`)

**An interactive bioacoustic monitoring, telemetry, weather correlation, and audio/spectrogram visualisation platform developed by the Connected Environments Lab at UCL CASA in collaboration with UCL CBER and Yeo Valley.**

This repository houses the **cloud ingestion configurations and interactive web visualisation suite** (`yeo-vis`) used to explore real-time biodiversity detections (birds & bats), edge node hardware health, habitat comparisons, daily weather overlays, and ultrasonic/acoustic field recordings captured across the Yeo Valley estate.

> [!NOTE]
> **Where is the Hardware & Edge Firmware Build Documentation?**
> All edge hardware setup, Arduino UNO Q / Raspberry Pi build guides, Acoupi edge configuration, LoRaWAN (`LA66`) and 4G cellular (`A7670E`) drivers, and field handover notes now live in the dedicated build repository: **[`djdunc/acoupi-yeo-valley`](https://github.com/djdunc/acoupi-yeo-valley)**. Legacy copies in the [`archive/`](archive/) directory of this repo are retained strictly for historical reference and **can be safely ignored by newcomers**.

---

## Purpose of This Guide

1. **Visualisation Showcase**: An overview of pages, charts, maps, weather/habitat analytics, and the interactive audio/spectrogram explorer created for the Yeo Valley deployment (screenshots in [`assets/`](assets/)).
2. **Data Pipeline & Architecture**: How compact live telemetry in **InfluxDB v2**, daily local weather data, and field audio recordings in **Silo / MinIO S3** are combined dynamically in the browser.
3. **Repository Tour & Operations**: How the codebase is structured, how to configure secrets and access protection, how to run the dashboard locally, and how updates are deployed via GitHub Actions and Portainer.

---

## Data & Visualisation Architecture

Capturing continuous 192 kHz 16-bit uncompressed ultrasonic audio in the field generates **~1.4 GB per hour (~33 GB/day per node)**. Because streaming raw audio over 4G cellular or LoRaWAN would rapidly drain solar batteries and SIM data budgets, the platform uses a **decoupled two-tier data architecture** that the visualisation app brings back together:

```text
[ 15 Solar Edge Nodes in Yeo Valley (Acoupi UNO Q: BirdNET & BatDetect2) ]
  │
  ├──► Tier 1: Live Detection Metadata & System Heartbeats (LoRaWAN / 4G Cellular / Wi-Fi)
  │      │  Compact JSON / binary payloads: Species ID (s), Confidence (c), CPU, RAM, SHM
  │      ▼
  │    [ MQTT Broker (mqtt.cetools.org) ] ──► [ Telegraf (sample-telegraf.conf) ] ──► [ InfluxDB v2 (CE_yeo) ]
  │
  └──► Tier 2: Field Audio Archive (.wav, synced from edge SD storage)
         │  3-second acoustic & 192 kHz ultrasonic clips (<device>/recordings/<bats|birds>/YYYY/M/D/*.wav)
         ▼
       [ Silo / MinIO S3 Bucket (buckets.cetools.org/yeo) ]
         │
         ▼
[ Streamlit Visualisation Application (yeo-vis.py + helper modules) ]
  ├── Renders on-demand spectrograms & time-expanded bat WAV audio from S3 (spectrogram_service.py)
  ├── Correlates S3 WAV recordings with InfluxDB classifications via range queries (metadata_correlator.py)
  └── Overlays Bishop Sutton / Yeo Valley daily Open-Meteo weather records (data_explorer.py)
```

---

## 15-Site / 5-Habitat Deployment Network

The production deployment consists of **15 solar-powered Acoupi UNO Q nodes** grouped evenly across **5 habitat zones** (3 monitoring sites per habitat, defined centrally in [`habitat_config.py`](habitat_config.py)):

| Habitat Zone | Sites | Deployed Nodes |
| :--- | :--- | :--- |
| **Dairy pasture** | Sites 1–3 | `UNOQ-31-YV`, `UNOQ-17-YV`, `UNOQ-19-YV` |
| **Permanent pasture** | Sites 4–6 | `UNOQ-18-YV`, `UNOQ-14-YV`, `UNOQ-25-YV` |
| **Wood pasture** | Sites 7–9 | `UNOQ-30-YV`, `UNOQ-22-YV`, `UNOQ-29-YV` |
| **Ancient woodland** | Sites 10–12 | `UNOQ-20-YV`, `UNOQ-23-YV`, `UNOQ-13-YV` |
| **Arable** | Sites 13–15 | `UNOQ-15-YV`, `UNOQ-21-YV`, `UNOQ-24-YV` |

---

## Visualisation Tour: Web Pages & Interactive Views

Screenshots in the [`assets/`](assets/) directory are stored at high resolution ($3200 \times 2000$ Retina) for direct use in presentations and reports.

### 1. Deployed Devices Dashboard & Species Activity Timeline
**Entry point:** [`yeo-vis.py`](yeo-vis.py) (`Devices` → `Deployed Devices`)

The primary landing page tracks all 15 official solar-powered monitoring stations deployed across the Yeo Valley estate (`UNOQ-13-YV` through `UNOQ-31-YV`), protected by a built-in password gate (`APP_PASSWORD`).
* **Sidebar Controls**: Filter by **Habitat Zone** or individual node (canonicalised per hardware MAC with legacy aliases merged), adjust the time window (`Last 24 Hours` to `Last 30 Days`), tune the model **Confidence Threshold** slider ($0.00 - 1.00$), filter by taxa (`Birds Only`, `Bats Only`, or `All Species`), and toggle false-positive filters (such as suspected BirdNET *Spotted Crake* ID 238 classifications).
* **Live Node Health**: Real-time Online / Stale / Offline status indicators grouped by habitat (backed by 90-day last-seen heartbeat lookups so offline nodes remain visible) alongside a 24-hour heartbeat pulse sparkline.
* **KPI Summary Banner**: Instant readout of **High-Confidence Detections**, **Unique Species Identified**, **Top Species**, **Average Confidence**, and **Active Reporting Nodes**.
* **Species Activity Timeline**: A full-width interactive scatter plot of the top 15 active species where marker size scales with ML confidence, colour distinguishes birds vs. bats, and **astronomical sunset-to-sunrise bands** (computed dynamically for Yeo Valley's coordinates via `Astral`) shade nocturnal windows.

![Deployed Devices Dashboard & Species Activity Timeline](assets/01-dashboard-overview-timeline.png)

---

### 2. Species Leaderboard & Diurnal / Nocturnal Activity Profile
**Entry point:** [`yeo-vis.py`](yeo-vis.py) (Main panel below the Activity Timeline)

Scrolling down the main dashboard reveals two complementary ecological views:
* **Species Leaderboard**: An interactive ranking of every species detected within the selected window, complete with scientific taxonomy, category tags, embedded detection count progress bars, maximum confidence, and mean confidence scores.
* **Diurnal & Nocturnal Activity Profile (24-Hour Distribution)**: A stacked 24-hour bar chart (`00:00` to `23:00 UTC`) illustrating the ecological handover between **diurnal bird chorus peaks** (dawn and late afternoon in green) and **nocturnal bat echolocation activity** (dusk through dawn in purple).

![Species Leaderboard](assets/02-species-leaderboard-diurnal.png)

![Diurnal & Nocturnal 24-Hour Activity Profile](assets/03-diurnal-nocturnal-profile.png)

---

### 3. Diagnostic & Ecological Sub-Tabs
At the bottom of the dashboard, five dedicated tabs provide granular operational and ecological inspection:

#### Tab 1: Recent Detections Feed
Displays a live chronological table of the 50 most recent high-confidence detections across the fleet, showing exact UTC timestamps, friendly device names and MAC addresses, common and scientific names, taxa category, and model confidence.

![Recent Detections Feed Tab](assets/04-tab-recent-detections.png)

#### Tab 2: Hardware & System Telemetry
Tracks embedded Linux health metrics transmitted inside node heartbeat payloads (`acoupi_heartbeat`):
* **CPU Utilization (%)**: Monitors edge inference load from `BirdNET` and `BatDetect2`.
* **Free Memory (MB)**: Ensures long-running edge workers are not leaking RAM.
* **RAM Disk (`/run/shm`) Space (MB)**: Verifies that temporary in-memory audio buffers are properly cleaned up after inference so SD cards are protected from excessive wear.

![Hardware & System Telemetry Tab](assets/05-tab-hardware-telemetry.png)

#### Tab 3: Device Operational Activity Heatmaps (24h Diurnal Grid)
Field IoT devices contend with solar battery depletion, canopy shading, and rural cellular/LoRaWAN attenuation. This tab renders a compact side-by-side **24-Hour × Calendar Day Operational Matrix** for each node (device name, MAC, and colour-coded uptime summary on the left; slim 24-row heatmap on the right so multiple nodes fit on screen at once):
* **Green** cells indicate hours where the node successfully transmitted at least one heartbeat or detection payload.
* **Red** cells highlight silent/offline hours, immediately revealing solar duty-cycling patterns or connectivity dropouts alongside calculated **Operational Uptime (%)** metrics.

![Device Operational Activity Heatmaps Tab](assets/06-tab-operational-heatmaps.png)

#### Tab 4: Active Node Map View
Embeds an interactive **Leaflet.js** map with switchable **Esri World Imagery (Satellite)** and **OpenStreetMap (Street)** layers, automatically fitting bounds to the active sensors in the current filter view and displaying site numbers and habitat zones in marker popups.

![Active Node Map View Tab](assets/07-tab-map-view.png)

#### Tab 5: Species Reference List
Provides a searchable, sortable browser for the platform's master taxonomy tables ([`data/yeo_valley_bird_species_list.csv`](data/yeo_valley_bird_species_list.csv) and [`data/yeo_valley_bat_species_list.csv`](data/yeo_valley_bat_species_list.csv)), mapping numeric edge IDs (`species_id`) to **208 British bird species** and **17 British bat species**.

![Species Reference Catalog Tab](assets/08-tab-species-reference.png)

---

### 4. Test & Setup Devices View
**Entry point:** [`yeo-vis.py`](yeo-vis.py) (`Devices` → `Test / Setup Devices`)

Separates experimental lab benches, allotment soak-test rigs (`UNOQ-4-allotment-cellular`, `UNOQ-2-allotment-wifi`), and LoRaWAN test units from the official Yeo Valley estate statistics so makers can validate new firmware, solar configurations, and radio links without polluting production biodiversity metrics.

![Test & Setup Devices View](assets/09-test-setup-devices.png)

---

### 5. Bioacoustic Recording & Spectrogram Explorer
**Entry point:** [`recording_explorer.py`](recording_explorer.py), [`s3_service.py`](s3_service.py), [`spectrogram_service.py`](spectrogram_service.py), [`metadata_correlator.py`](metadata_correlator.py) (`Devices` → `Recording Explorer`)

The **Recording Explorer** bridges the two storage tiers—discovering `.wav` recordings in the **Silo / MinIO S3 bucket** (`https://buckets.cetools.org/yeo`, displaying the live total recording count in the page header) and dynamically matching them to **InfluxDB** machine learning classifications using fast range queries and `numpy.searchsorted` timestamp matching ($\pm 4\text{ seconds}$).

Key features built into this view:
* **By Date & By Species Type (All Dates) Browsing**: Inspect a single day's recordings or browse all recordings across every date on a node grouped by ecological guild (*Pipistrelles*, *Myotis Bats*, *Horseshoe Bats*, *Warblers*, *Finches*, *Thrushes*, *Raptors & Owls*, *Waterfowl & Rails*, etc.) with a breakdown table.
* **On-Demand Spectrogram Generation & Two-Tier Caching**: [`spectrogram_service.py`](spectrogram_service.py) renders high-resolution ultrasonic and acoustic spectrograms directly from S3 `.wav` files in parallel (using NumPy and Pillow with an inferno colourmap), caching rendered PNGs in memory and in a bounded `/tmp/spectrogram_cache` directory while keeping MinIO strictly read-only. Includes modal zoom view and PNG/WAV downloads.
* **Ultrasonic Bat Time-Expansion Playback**: Standard HTML5 `<audio>` players preserve pitch when slowing playback, leaving ultrasonic bat calls ($20\text{–}120\text{ kHz}$) inaudible. For bat recordings, [`spectrogram_service.py`](spectrogram_service.py) generates time-expanded WAV buffers on demand (`0.05x` to `0.5x`, defaulting to `0.1x` / 10× slower) so a $45\text{ kHz}$ *Soprano pipistrelle* call shifts down to an audible $4.5\text{ kHz}$ chirp in any browser.

#### Ultrasonic Bat Gallery (`BatDetect2`)
![Recording Explorer Overview — Bats](assets/10-recording-explorer-overview.png)

![Recording Explorer 3-Column Bat Spectrogram & Ultrasonic Player Gallery](assets/11-recording-explorer-bat-gallery.png)

#### Acoustic Bird Gallery (`BirdNET`)
Switching the sidebar radio to `Birds (BirdNET)` loads acoustic bird spectrograms and native WAV audio players alongside matched InfluxDB confidence badges and direct WAV/PNG download links.

![Recording Explorer — BirdNET Gallery](assets/12-recording-explorer-bird-gallery.png)

---

### 6. Data Explorer (Detections & Weather Analytics)
**Entry point:** [`data_explorer.py`](data_explorer.py), [`fetch_weather.py`](fetch_weather.py) (`Devices` → `Data Explorer`)

Provides multi-day analytical panels combining daily bioacoustic detection matrices across devices and habitat zones with daily local Bishop Sutton / Yeo Valley meteorological data from **Open-Meteo** ([`data/bishop_sutton_weather_daily.csv`](data/bishop_sutton_weather_daily.csv)), allowing exploration of how temperature, rainfall, wind speed, and habitat type influence bird and bat activity.

---

### 7. Project Info, Satellite Map & Field Deployment Gallery
**Entry point:** [`yeo-vis.py`](yeo-vis.py) (`Devices` → `Info + Map`)

Provides stakeholders with an overview of the 15-node / 5-habitat Yeo Valley monitoring network, an interactive satellite map of all deployed sensor coordinates, a **15-Site Habitat Deployment Plan** summary table, and a habitat-grouped 3-column photographic directory of all 15 physical solar-powered **Acoupi UNO Q** field installations (`UNOQ-13-YV` through `UNOQ-31-YV`), complete with MAC addresses, firmware versions, and direct Google Maps links.

![Project Info & Satellite Map Overview](assets/13-info-and-map-overview.png)

![Deployed Nodes Field Installation Photos](assets/14-deployed-nodes-field-photos.png)

---

## Repository Structure

Newcomers only need to focus on the root Python application files, `data/`, and `assets/`. Everything inside `archive/` is legacy hardware/handover documentation that now lives in **[`djdunc/acoupi-yeo-valley`](https://github.com/djdunc/acoupi-yeo-valley)** and **can be ignored**.

```text
yeo-acoupi/
├── yeo-vis.py                   # Main Streamlit dashboard (auth gate, Deployed, Test/Setup, Info + Map, 5 analytics tabs)
├── habitat_config.py            # 15-site / 5-habitat deployment assignments, legacy aliases & natural/habitat sort keys
├── recording_explorer.py        # S3 Spectrogram & Audio Explorer (By Date & By Species Type browsing)
├── s3_service.py                # MinIO / Silo S3 WAV-first discovery, parallel bucket counting & SigV4 presigned URLs
├── spectrogram_service.py       # On-demand NumPy/Pillow spectrogram renderer, two-tier cache & bat time-expansion WAVs
├── metadata_correlator.py       # Range-queried numpy.searchsorted timestamp correlator matching S3 WAVs to InfluxDB
├── data_explorer.py             # Multi-day detection matrices & Bishop Sutton / Yeo Valley weather correlation views
├── fetch_weather.py             # Open-Meteo daily weather fetcher updating data/bishop_sutton_weather_daily.csv
├── db-cleaner.py                # Maintenance utility for pruning retired/test device series from InfluxDB v2
├── sample-telegraf.conf         # Production Telegraf MQTT consumer (json_v2) -> InfluxDB v2 pipeline config
├── sample-program.conf          # Sample Acoupi edge configuration reference
├── Dockerfile & compose.yaml    # Containerisation and Nginx WebSocket reverse proxy configs
├── nginx.conf & Dockerfile.nginx
├── requirements.txt             # Python dependencies for the Streamlit visualisation app
├── how-to-update.md             # Step-by-step CI/CD & Portainer deployment runbook
├── architecture-notes.md        # Next-gen web architecture evaluation (Jamstack vs. Live MQTT WSS vs. FastAPI)
├── AGENTS.md                    # Platform engineering guide & multi-modal sensor expansion blueprint
├── assets/                      # High-resolution screenshots of dashboard views (for presentations/docs)
├── data/
│   ├── yeo_valley_bird_species_list.csv   # 208 British bird species lookup table (ID, class, common & scientific name)
│   ├── yeo_valley_bat_species_list.csv    # 17 British bat species lookup table
│   ├── bishop_sutton_weather_daily.csv    # Daily local meteorological observations (Open-Meteo)
│   ├── assets/img/                        # Field installation photos for all 15 deployed nodes (UNOQ-13-YV to UNOQ-31-YV)
│   ├── energy/                            # Solar/power test logs
│   └── UNOQ/20260531/                     # Sample 3-second 192 kHz bat WAV recordings & spectrogram PNGs
└── archive/                     # DEPRECATED / IGNORE: Moved to https://github.com/djdunc/acoupi-yeo-valley
```

---

## Key Visualisation Engineering Highlights

If you are maintaining or extending the visualisation app, keep these core design patterns in mind:

1. **Multi-Tier Device Identity & Habitat Grouping ([`yeo-vis.py`](yeo-vis.py), [`habitat_config.py`](habitat_config.py), [`s3_service.py`](s3_service.py))**:
   * Field hardware transitions across multiple identifiers over its lifecycle: hardware MAC addresses (`14:b5:cd:e9:a9:c7`), Linux hostnames (`yeo-unoq-14`), legacy tags (`UNOQ-10-YV`), and formal deployment names (`UNOQ-29-YV`).
   * `DEVICE_NAME_OVERRIDES`, `STATIC_ALIAS_TO_CANONICAL`, `COORDINATE_OVERRIDES`, and `habitat_config.SITE_ASSIGNMENTS` deduplicate devices to canonical MAC IDs and sort nodes consistently by habitat and site number.
2. **WAV-First S3 Discovery & Zero-Padding Resilience ([`s3_service.py`](s3_service.py))**:
   * Different edge upload scripts format date directories with or without leading zeros (`2026/8/5/` vs. `2026/08/05/`). `list_recordings_for_day()` queries both prefix variations, ignores `evidence-*` paths, and generates path-style SigV4 presigned URLs so both public and private buckets work seamlessly.
3. **On-Demand Spectrogram Rendering & Time-Expanded Bat Audio ([`spectrogram_service.py`](spectrogram_service.py))**:
   * Generates spectrograms and time-expanded WAV audio directly from S3 `.wav` files using NumPy, Pillow, and Python's `wave` module, backed by a thread-safe in-memory LRU cache and bounded `/tmp/spectrogram_cache` disk cache.
4. **Vectorised Timestamp Correlation ([`metadata_correlator.py`](metadata_correlator.py))**:
   * Because S3 filenames and InfluxDB telemetry do not share a foreign key, `correlate_recordings_for_device()` and `correlate_recordings_with_detections()` fetch InfluxDB detections in range queries and use `numpy.searchsorted` to match recording timestamps within $\pm 4\text{ seconds}$.
5. **Access Control & Analytics ([`yeo-vis.py`](yeo-vis.py))**:
   * All views sit behind a constant-time password gate (`APP_PASSWORD` environment variable / Streamlit secret, with a salted PBKDF2-HMAC-SHA256 fallback hash so no plaintext password is stored in git). Footer telemetry tracks live WebSocket viewers, UTC daily views, and Matomo page events across every tab.

---

## Quick Start: Running the Dashboard Locally

### 1. Clone & Set Up Virtual Environment
```bash
git clone https://github.com/ucl-casa-ce/yeo-acoupi.git
cd yeo-acoupi
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

### 2. Configure Secrets
Create `.streamlit/secrets.toml` (note: connecting to the internal UCL CETools InfluxDB instance requires an active **UCL VPN** connection):
```toml
INFLUX_URL = "http://128.40.193.25:8086"
INFLUX_TOKEN = "<your-influx-read-token>"
INFLUX_ORG = "UCL-CE"
INFLUX_BUCKET = "CE_yeo"
APP_PASSWORD = "<your-dashboard-password>"

[s3]
ENDPOINT_URL = "https://buckets.cetools.org"
ACCESS_KEY = "<your-s3-access-key>"
SECRET_KEY = "<your-s3-secret-key>"
BUCKET_NAME = "yeo"
```

### 3. Launch the Dashboard
```bash
./venv/bin/streamlit run yeo-vis.py
```
Open **`http://localhost:8501`** in your browser.

### 4. Production Deployment
Pushing to `main` triggers [`.github/workflows/docker-publish.yml`](.github/workflows/docker-publish.yml) to build and publish `ghcr.io/ucl-casa-ce/yeo-acoupi-vis:latest` (with `--pull --no-cache`). Pull the updated image and recreate the `dw-yeo-acoupi-vis` container in **Portainer** (optionally setting `APP_PASSWORD` in Portainer environment variables to rotate the login password without rebuilding). See [`how-to-update.md`](how-to-update.md) for the full deployment runbook.
