# Agent Thinking & Working Notes — "Edge AI, yogurt + bioindicators of ecosystem health"

> **Purpose:** Durable agent memory file stored alongside [`presentation-outline.md`](file:///Users/dunc/Library/CloudStorage/Dropbox/code/python/yeo-acoupi/about/presentation-outline.md) in `about/`. Captures verified evidence, analytical reasoning, factual checks, Reveal.js design plans, and open decisions so future sessions can seamlessly grab screenshots/data samples and build the Reveal.js deck without re-discovering context.
>
> **Created:** 2026-12-03

---

## 1. Request & Context Summary

* **Presenter:** Duncan Wilson (`d.j.wilson@ucl.ac.uk`), UCL Bartlett CASA (Connected Environments Lab).
* **Talk title:** *"Edge AI, yogurt + bioindicators of ecosystem health"*
* **Venue & audience:** UCL Bartlett CASA, **general audience** (next week).
* **Intended delivery format:** Simple **Reveal.js** web presentation living in `/Users/dunc/Library/CloudStorage/Dropbox/code/python/yeo-acoupi/about/`.
* **Current phase:** Nail the high-level structure and talking points first (`presentation-outline.md`), **before** grabbing fresh screenshots/data samples from `yeo.cetools.org` and building the Reveal.js HTML deck.
* **User's 6 required topic pillars:**
  1. What is the global challenge this work is responding to?
  2. What is the problem we are focusing on?
  3. What are the technical building blocks of this project?
  4. What data science does that allow us to do?
  5. What are we hoping to find?
  6. What call to action does this create?

---

## 2. Verified Source Evidence (Direct Extraction)

### 2.1 Repository & Live Platform (`ucl-casa-ce/yeo-acoupi` + `yeo.cetools.org`)
* **Collaborators:** Connected Environments Lab at **UCL CASA**, **UCL CBER**, and **Yeo Valley**.
* **Edge hardware & firmware repo:** Build documentation lives in [`djdunc/acoupi-yeo-valley`](https://github.com/djdunc/acoupi-yeo-valley). Edge nodes are solar-powered **Acoupi UNO Q** devices (Arduino UNO Q Linux MPU) with **UltraMic 192K 16-bit** ultrasonic microphones (`sample-program.conf`), 4G cellular (`A7670E`), LoRaWAN (`LA66`), or Wi-Fi.
* **Deployed fleet count (subtle discrepancy noticed & resolved):**
  * `README.md` mentions *"10 official solar-powered monitoring stations (`UNOQ-14-YV` through `UNOQ-31-YV`)"*.
  * `yeo-vis.py` (`DEPLOYED_METADATA`, lines 110–123) actually lists **12** deployed stations (`UNOQ-14, 15, 17, 18, 19, 20, 21, 22, 24, 29, 30, 31-YV`) spanning lat `51.266–51.330`, lon `-2.709 to -2.672` (Somerset / Mendip Hills / Blagdon area).
  * *Decision:* In the outline, say "10–12 solar-powered nodes" and flag confirming the exact current live count on `yeo.cetools.org` before locking slide numbers.
* **Species catalogues (`data/`):**
  * **208 British bird species** (`yeo_valley_bird_species_list.csv`, BirdNET).
  * **17 British bat species** (`yeo_valley_bat_species_list.csv`, BatDetect2) — includes Pipistrelles, Myotis, Noctule/Leisler's/Serotine, Long-eared, Barbastelle, and Greater & Lesser horseshoe bats.
* **Data physics & two-tier architecture (`README.md`, `AGENTS.md`, `sample-program.conf`):**
  * 192 kHz 16-bit continuous mono audio ≈ **1.4 GB/hour ≈ 33 GB/day per node** (~1.15 MB per 3-second `.wav` clip — verified directly on `data/UNOQ/20260531/interesting/20260530_215451.wav` = 1,152,044 bytes!).
  * **Tier 1 (Live):** Edge inference (`BirdNET` + `BatDetect2` via `acoupi`) → compact species ID (`s`), confidence (`c`), and system heartbeats (CPU, free RAM, `/run/shm`) → LoRaWAN / 4G / Wi-Fi → MQTT (`mqtt.cetools.org`) → Telegraf → InfluxDB v2 (`CE_yeo`).
  * **Tier 2 (Rich media):** 3-second `.wav` clips + `.png` spectrograms buffered in `/run/shm` RAM disk (protects SD cards), stored locally, and synced to MinIO / Silo S3 (`buckets.cetools.org/yeo`).
  * **Dynamic correlation (`metadata_correlator.py`):** Matches S3 filenames (`YYYYMMDD_HHMMSS`) to InfluxDB detections via a **±4–5 second sliding window** (no shared foreign key).
  * **Cellular overhead finding (`AGENTS.md` §3.2):** ~92% of hourly cellular traffic is TCP/TLS handshake overhead; batching daily vs hourly saves ~157 MB/year/node (radio uptime drops from ~109 h/yr to ~4.6 h/yr).
* **Real data observed in existing `assets/` screenshots (captured 16 Nov 2026):**
  * `01-dashboard-overview-timeline.png` (7-day window, Nov 10–16 2026, 9 active nodes): **3,826 high-confidence detections**, **79 unique species**, **86.5% average confidence**, Top species = **Tawny Owl**.
  * Timeline clearly shows nocturnal **Tawny Owl** & **Soprano pipistrelle** alongside diurnal **Rook, Wren, Blackbird, Pheasant, Redwing, Long-tailed Tit, Magpie, Robin, Meadow Pipit, Dunnock, Buzzard, Great Spotted Woodpecker, Pied Wagtail**.
  * `03-diurnal-nocturnal-profile.png`: Clear 24-hour bird (green) / bat (purple) handover; recent detections table shows **Daubenton's bat**, **Soprano pipistrelle**, and **Lesser horseshoe bat** (*Rhinolophus hipposideros*) active around 17:00–18:30 UTC in **mid-November**!
  * Known false-positive UX: Sidebar has an explicit **"Hide Spotted Crake (ID 238)"** toggle — great tangible story of human-in-the-loop ML transparency.
* **Web Audio API Ultrasonic Player (`recording_explorer.py`, `AGENTS.md` §2.4):**
  * **Crucial physics check:** Standard HTML5 `<audio>` elements **preserve pitch** when `playbackRate` is lowered, so slowing a 45 kHz bat call to 0.1× leaves it at 45 kHz (inaudible!).
  * The custom Web Audio API player uses `AudioBufferSourceNode` with `source.playbackRate.value = 0.1` (**pitch preservation disabled**), which genuinely shifts 45 kHz down 10× to an audible **4.5 kHz**.
  * *(Note: An earlier draft in `/Users/dunc/Library/CloudStorage/Dropbox/code/CASA/bioacoustic-edgeai/presentation-outline.md` accidentally said "one-tenth speed without changing the pitch" — that was inverted! Fixed accurately in our outline.)*

### 2.2 Paper 1: *Shazam for Bats* (Gallacher, Wilson, Fairbrass et al., IET Smart Cities, 2021)
* **Direct lineage:** Duncan Wilson is corresponding author; UCL CASA + UCL CBER + UCL CS + Intel Labs Europe + Edinburgh.
* **Deployment:** 15 mains-powered, Wi-Fi-connected Intel Edison **Echo Boxes** (Dodotronic Ultramic 192k mic, resin-cast weatherproof insert) mounted 4 m up on lamp posts across **Queen Elizabeth Olympic Park** (Smart Sustainable District).
* **Stakeholder workshop (30+ attendees — ecologists, park owners, land managers, park users):**
  * Coined the **"data paradox"**: too much raw data to process in time after a survey, yet too little data over time/space for long-term decisions (*"little more than guesswork"*).
  * Ecologists flagged ML "black box" concerns and stated they typically require **>85% confidence**.
  * Strong preference for **interactive spatial-temporal maps** over spreadsheets to persuade senior decision-makers and engage the public.
* **Key quantitative & ecological findings:**
  * Intended for 3 months (May 2017); kept running **4+ years** at stakeholders' request.
  * **300,000+ bat calls** in 4 months (Jun–Oct 2017, 12 reliable sensors): avg **7,000/night**, peak **20,000+/night**.
  * **Edge data reduction:** **180 GB/day** of raw audio across 12 devices reduced to **2.1 MB/day** of detections sent to cloud (~85,000× reduction!).
  * **Spectrogram → CNN framing:** 3-second 1.1 MB `.wav` → Discrete FFT spectrogram (bat calls appear as bright **"hockey-stick"** shapes) → computer-vision CNN detection + species classification (6 s processing per 3 s clip on Intel Edison).
  * **Ecological discovery 1 (Artificial roosts):** Sensor 7 next to water & a bridge with artificial bat roosts recorded **~90% of nightly bat calls**, validating park biodiversity investments.
  * **Ecological discovery 2 (October spike):** Huge unexpected **October hunting spike** (pre-hibernation feeding) — occurring *after* traditional September bat surveys end.
  * **Visualisation catches false positives:** Daytime "bat" detections revealed ultrasonic noise from **gardening equipment**.
  * **Engineering lesson:** *"We might as well be sending them to the moon"* — **Apollo 13 recovery testing** in the lab (recovering from faults strictly via remote SSH, no physical resets or USB cables).

### 2.3 Paper 2: *Future of Edge AI in biodiversity monitoring* (Vuilliomenet, Jones & Wilson, MEE, 2025/26)
* **Scope:** Targeted systematic review of **82 studies (2017–2025)** across acoustic (32), vision (35), tracking (7), environmental sensing (4), and other (4). Annual publications grew from **3 (2017) to 19 (2025)**; nearly half combine on-device AI + connectivity (n=39).
* **Core thesis:** Ecological decisions are slowed by the **gap between collecting and analysing** biodiversity data. Edge AI complements retrospective *"collect-upload-analyse"* with **real-time responsive sensing** (edge-to-cloud continuum).
* **BLERP framework:** Bandwidth, Latency, Economic cost, Reliability, Privacy — noting these trade-offs vary by geography/socioeconomic context (research is heavily concentrated in Europe, North America, and Australia, under-representing LMIC biodiversity hotspots).
* **Four Edge AI System Types (Fig. 5 & Table 2):**
  * **Type I — TinyML (MCUs):** Ultra-low-power, quantised INT8 models, single-taxon / rare-event detection (illegal logging chainsaws, mosquitoes, honeybee queens).
  * **Type II — Edge AI (SBCs):** Multi-species CNNs (BirdNET, BatDetect2, YOLO), real-time classification & validation — **explicitly cites `acoupi` (Vuilliomenet et al., 2025) here**! Primary bottleneck = energy consumption (requires mains or solar).
  * **Type III — Distributed Edge AI:** Low-power MCU nodes + local SBC gateway for landscape-scale / multi-modal fusion.
  * **Type IV — Cloud AI:** Raw data streamed/batched to remote servers (highest data completeness, highest energy/connectivity cost).
* **Holistic co-design & reproducibility gaps:**
  * Hardware, AI model, connectivity, and energy budget are **tightly coupled**.
  * Across the 82 studies: **<50%** report quantitative energy consumption, **~1/3** report duty cycles, only **16%** report model size, **40%** report inference time.
  * Proposes a **7-domain Reporting Framework (Table 3):** Bill of materials, Energy budget, AI model spec, Duty cycle, Field accuracy & drift, Data management/retention, Technical expertise.
* **Three future opportunities (§4.1) & four ethical/practical tensions (§4.2–4.3):**
  * Opportunities: (1) species ID → **behaviour & physiology** (feeding buzzes, alarm calls, movement); (2) **multi-modal sensor fusion** (acoustics + vision + abiotic environment); (3) direct integration into operational/global biodiversity platforms (GBIF, Movebank, BirdWeather, EarthRanger, SMART).
  * Tensions: **model drift** in field weather/seasons; **irreversible on-device data-retention choices**; **e-waste & environmental footprint** of monitoring hardware; **human privacy & sensitive species location governance**.

---

## 3. Structural & Pedagogical Reasoning

1. **Why open with yogurt instead of Edge AI?**
   * For a general CASA audience, *"Edge AI + bioindicators"* sounds abstract; a pot of **Yeo Valley yogurt** is immediate, warm, and slightly surprising. It frames the entire talk as a relatable question: *what does the land behind our food actually sound like?*
2. **Why pair Olympic Park (*Shazam for Bats*) with Yeo Valley?**
   * CASA audiences love spatial/urban-to-rural arcs. Showing how a mains-powered, Wi-Fi smart-city project in London's Olympic Park evolved into a solar-powered, off-grid agricultural monitoring network in Somerset gives the talk intellectual depth and a clear engineering "why".
3. **Why make the 0.1× bat audio player the emotional climax (Slide 14)?**
   * General audiences remember **experiences**, not tables. Demonstrating the browser pitch-preservation trap and then letting the room *hear* a 45 kHz Somerset bat drop into audible space connects physics, software engineering, and natural wonder in 45 seconds.
   * **Offline safety net for Reveal.js:** Because Reveal.js is HTML/JS, we can build the exact same Web Audio API `AudioBufferSourceNode` (`playbackRate.value = 0.1`) directly inside Slide 14 pointing to the local repo file `../data/UNOQ/20260531/interesting/20260530_215451.wav` + `20260530_215451.png` — zero reliance on venue Wi-Fi or VPN!
4. **Why include the Operational Uptime Heatmaps & Spotted Crake toggle?**
   * Honesty builds huge trust with an academic/CASA room. Showing solar duty cycles, connectivity dropouts, and known BirdNET false positives proves this is a *real, hard-won field system*, not vapourware, and ties straight into the *MEE* review's call for transparent reporting.
5. **Why Reveal.js horizontal + vertical slides?**
   * Keeps the main talk brisk (~19 slides, ~25–30 min, compressible to ~13 slides for 15–20 min) while tucking deeper engineering/bibliometric material (`MEE` Fig. 6, cellular TCP overhead, Apollo 13 recovery, multi-modal stack) on vertical sub-slides for Q&A.

---

## 4. Reveal.js Implementation Plan (Next Phase)

When Duncan approves the outline and we move to building the deck in `about/`:
* **Directory layout in `about/`:**
  ```text
  about/
  ├── presentation-outline.md   # Human-facing outline & talking points
  ├── agent-notes.md            # This agent thinking/memory file
  ├── index.html                # Self-contained Reveal.js presentation
  ├── media/                    # Selected/cropped screenshots, diagrams, & audio clips for the deck
  └── README.md                 # Quick run instructions (python3 -m http.server)
  ```
* **Visual style for Reveal.js:**
  * Clean light/organic-dark alternating rhythm (dark deep-forest / slate hero slides for the nocturnal bat audio & title; crisp off-white analytical slides for diagrams and charts).
  * Consistent **colour language** matching `yeo-vis.py`: **Bird Green (`#2b8a3e`)** for diurnal/birds, **Bat Purple (`#5f3dc4`)** for nocturnal/bats, warm earth/cream accents for the Yeo Valley farm context.
  * Custom inline SVGs for the **33 GB/day compression diagram**, **4-box Two-Tier Pipeline**, and **4-Tier Edge AI Ladder** so they render razor-sharp at any resolution.
  * Speaker notes (`<aside class="notes">`) populated directly from `presentation-outline.md` so Duncan can press **`S`** in Reveal.js for Presenter View with timer + talking points!

---

## 5. Confirmed Decisions & Phase 2 Build Log

### Confirmed by Duncan (2026-12-03)
1. **Talk duration:** **25–30 minutes** (+ Q&A) -> 20 main horizontal slides + 3 optional vertical Q&A drill-down slides.
2. **Fleet numbers & field story:**
   * **12 live solar nodes** on Yeo Valley right now, with **3 more about to go out** -> **target 15 deployed for 1 full year** across 5 land-use types (great symmetry with the 15 Olympic Park Echo Boxes; ~500 GB/day raw ultrasonic audio across 15 nodes).
   * **Test unit on an allotment in North London** (`UNOQ-4-allotment-cellular` / `UNOQ-2-allotment-wifi`) — woven into Slide 6 (and visible in `assets/09-test-setup-devices.png` where Ring-necked Parakeets prove why urban soak-test rigs are kept separate from Somerset estate metrics).
3. **Monitoring schedule correction (Slide 5):**
   * **Birds are monitored 24 hours a day** (capturing diurnal songbirds plus nocturnal species like **Tawny Owls**).
   * **Bats switch on automatically from dusk to dawn**, dynamically tracking astronomical sunset/sunrise across the seasons.
4. **Strict formatting rule:** **NO EMOJIS** anywhere in the presentation or outline. Use clean inline SVG icons, geometric markers, and crisp typography instead.
5. **Spatial Data Science integration (Act 4, Slide 12 + Act 5, Slide 17):**
   * Grounded directly in `/Users/dunc/Library/CloudStorage/Dropbox/code/CASA/bioacoustic-edgeai/papers/Edge Sensor Deployment.pdf`.
   * **250 m × 250 m grid**, random stratified sampling near grid centroids.
   * Evolution from original 12-site / 4-habitat AudioMoth survey (dairy pasture, permanent pasture, wood pasture, ancient woodland) -> **15-site / 5-habitat Acoupi deployment** adding **arable fields** requested by Yeo Valley farmers while controlling spatial confounders (**elevation** 218 m vs 250–258 m; **tree cover within 125 m** 1.61–3.81% vs 23.45%).
   * Explicit 3-tier scientific scope from Page 4: (a) directly answerable now (habitat differences incl. dairy vs wood pasture & wintering waders; species occurrence/timing), (b) needs farm data overlays (livestock movements; cutting/harvesting schedules), (c) honest limit (fine-scale arable crop/field-size characteristics).
6. **Global challenge framing (Slide 3 — "techie, not biologist"):**
   * Own the engineer/technologist perspective candidly: frame the biodiversity emergency as a **measurement, sensing, and data-to-decisions crisis**.
   * Verified headlines: **7 of 9 Planetary Boundaries breached** (*PIK Planetary Health Check 2025*, cited in our MEE review), **−58% UK farmland bird decline since 1970** (*UK State of Nature 2023*), optional global **−73% wildlife decline 1970–2020** (*WWF Living Planet Report 2024*), plus policy/market demand for verifiable nature metrics.
7. **Interactive Bat Audio + Spectrogram Demo (Slide 15):**
   * Self-contained **Web Audio API 1.0× / 0.25× / 0.1× bat player** embedded directly in Reveal.js with a **live synchronised moving vertical playhead** over `20260601_030053.png` (and option to switch to `20260530_215451.png`) + **20 kHz human-hearing threshold line**. Works 100% offline.

### Phase 4 Redesign — iA Presenter Minimalist Template (2026-12-04)
* Duncan noted the poster-card edition still felt too busy and requested a Reveal.js template modelled after **`https://ia.net/presenter`** (iA Presenter).
* Stripped **all** UI chrome: zero cards, zero boxes, zero drop shadows, zero rounded image frames, zero pills, zero eyebrow kickers, zero corner source footnotes, zero scrim boxes, zero bullet lists, and zero emojis.
* Built 6 pure iA Presenter semantic layout classes in `about/styles.css` (`ia-cover`, `ia-statement`, `ia-split`, `ia-media`, `ia-columns`, `ia-demo`) on pure `#ffffff` / `#111111` canvases with `margin: 0`, edge-to-edge 50/50 split photography/maps, whisper-thin hairline column rules, and quiet Reveal.js controls (`opacity: 0.22`, `2px` progress bar).
* **30 main horizontal slides + 3 vertical Q&A slides** (under Slides 15, 16, and 26); interactive matte-black bat spectrogram player on **Slide 23**; all rich evidence, stats, and citations preserved in `<aside class="notes">` for Speaker View (`S`).
