# Edge AI, Yogurt + Bioindicators of Ecosystem Health

### Presentation Content Outline — UCL Bartlett CASA (General Audience)

> **Target venue:** UCL Bartlett Centre for Advanced Spatial Analysis (CASA) — general / mixed audience (assume curiosity, not specialist knowledge in ecology, machine learning, or embedded electronics).  
> **Presenter voice:** Connected-environments technologist & systems engineer collaborating with ecologists (UCL CBER) and land managers (Yeo Valley) — framing the global biodiversity crisis authentically as a **measurement, sensing, and data-to-decisions problem**.  
> **Target format:** Reveal.js web presentation in [`about/`](file:///Users/dunc/Library/CloudStorage/Dropbox/code/python/yeo-acoupi/about/) (horizontal main narrative + optional vertical drill-down slides for Q&A or deeper technical interest; **zero emojis**).  
> **Confirmed pacing:** **25–30 minutes** talking time + Q&A (20 main slides).  
> **Fleet status (confirmed):** **12 live solar nodes** deployed on Yeo Valley right now, with **3 more about to go out** (**target: 15 nodes for a full 1-year longitudinal study** across 5 land-use types), plus a **soak-test unit on an allotment in North London**.
>
> **Core sources:**
> - Live platform & repository: [`github.com/ucl-casa-ce/yeo-acoupi`](https://github.com/ucl-casa-ce/yeo-acoupi) & [`yeo.cetools.org`](https://yeo.cetools.org) (plus edge build repo [`djdunc/acoupi-yeo-valley`](https://github.com/djdunc/acoupi-yeo-valley))
> - Gallacher, S., Wilson, D., Fairbrass, A., Turmukhambetov, D., Firman, M., Kreitmayer, S., Mac Aodha, O., Brostow, G. & Jones, K. (2021). *Shazam for Bats: Internet of Things for Continuous Real-Time Biodiversity Monitoring*. IET Smart Cities, 3, 171–183.
> - Vuilliomenet, A., Jones, K. E. & Wilson, D. (2025/2026). *Future of Edge AI in biodiversity monitoring*. Methods in Ecology and Evolution (review of 82 studies, 2017–2025), alongside `acoupi` (Vuilliomenet et al., 2025, *MEE*).
> - Yeo Valley Edge Sensor Deployment Design (`Edge Sensor Deployment.pdf` — 250 m stratified spatial sampling grid across 5 land-use types).

---

## High-Level Story Arc (Reveal.js Slide Map)

| Act | Section | Main Slides | Time | Narrative Beat |
| :--- | :--- | :---: | :---: | :--- |
| **0** | **Hook & Title** | 1–2 | 2 min | From a pot of yogurt in your fridge to a farm that listens to itself |
| **1** | **The Global Challenge** | 3–4 | 4 min | Rapid biodiversity loss meets the measurement crisis, "data paradox", and latency gap |
| **2** | **The Problem We Focus On** | 5–7 | 4 min | 24-hour birds + dusk-to-dawn seasonal bats on working farmland; Olympic Park → North London allotment → Yeo Valley |
| **3** | **Technical Building Blocks** | 8–11 | 6 min | The 33 GB/day wall → "stream the decision, not the sound" → Edge AI taxonomy & the 4-stage `acoupi` pipeline |
| **4** | **What Data Science Allows** | 12–16 | 8 min | **Spatial sampling design (250 m grid, 5 habitats)**, 24-hour rhythms, transparent confidence & false positives, **hearing a bat at 0.1×**, and self-monitoring hardware |
| **5** | **What We Hope to Find** | 17–18 | 3–4 min | What the spatial grid can & cannot answer, seasonal surprises, multi-modal futures, and honest limits |
| **6** | **Call to Action** | 19–20 | 3 min | Monitor where decisions happen, co-design across disciplines, open tools, and return to the yogurt |

---

## Act 0 — Title & Opening Hook (~2 min)

### Slide 1: Title — *"Edge AI, yogurt + bioindicators of ecosystem health"*
* **On-slide visual:** Full-bleed dark-overlay field photograph from the Yeo Valley estate (`UNOQ-14-YV.jpeg` — solar sensor overlooking green Somerset hills) with crisp typography, UCL Bartlett CASA / Connected Environments Lab, UCL CBER, and Yeo Valley credits, plus `yeo.cetools.org`.
* **Talking points:**
  * Welcome everyone — three things you do not usually see in the same sentence: **Edge AI**, **yogurt**, and **bioindicators of ecosystem health**.
  * Promise of the talk: *"Over the next 25 minutes, I want to show you how a working organic dairy farm in Somerset is quietly listening to its own wildlife 24 hours a day — let you actually hear a bat whose voice is normally completely invisible to human ears — and show how spatial data science and connected sensors can change how we measure ecosystem health."*

### Slide 2: *"Start in your fridge"*
* **On-slide visual:** Split composition: Yeo Valley organic dairy context on the left → solar-powered Acoupi listening station mounted in a Somerset pasture (`UNOQ-21-YV.jpeg`) on the right.
* **Talking points:**
  * Almost everyone in the room recognises **Yeo Valley** from the supermarket shelf.
  * When we buy food, we see labels — *organic*, *regenerative*, *nature-friendly* — but how do we actually **measure** whether a working landscape is healthy for wildlife, day after day, season after season?
  * Across the Yeo Valley estate, in a collaboration between **UCL CASA's Connected Environments Lab**, **UCL CBER**, and **Yeo Valley**, small solar-powered listening computers are sitting out in pastures, woodlands, and arable fields — turning the soundscape of the farm into continuous ecological data.
* **Transition:** *"To see why we need computers listening in fields, let's step back to a much bigger global problem."*

---

## Act 1 — What Is the Global Challenge? (~4 min)

### Slide 3: *"A biodiversity crisis — and a measurement crisis"*
* **On-slide visual:** Three clean metric cards progressing from *global* → *UK farmland* → *the engineering gap*:
  1. **7 of 9** Planetary Boundaries breached — *Biosphere Integrity* deep in the high-risk zone *(PIK Planetary Health Check, 2025 — cited in our MEE review)*.
  2. **−58%** average decline in UK farmland bird populations since 1970 *(UK State of Nature, 2023)* — *(with −73% average decline in monitored global wildlife populations since 1970, WWF Living Planet Report 2024)*.
  3. **The Measurement Gap:** Policy, planners, and food producers increasingly have to *prove* biodiversity outcomes (e.g. UK Biodiversity Net Gain, farm stewardship) — yet ecological measurement is still largely manual and episodic.
* **Talking points (authentic "techie" framing):**
  * *"Full disclosure — I'm the engineer and technologist in this collaboration, not the biologist or conservationist. I work alongside ecologists at UCL CBER, and what pulled me into this field is that biodiversity loss isn't only an ecological crisis — it's a **massive measurement and data problem**."*
  * Keep the macro biology grounded in two indisputable facts: globally, **7 of 9 planetary boundaries are breached** (including biosphere integrity), and right here in the UK, **farmland birds have declined by ~58% since 1970**.
  * Pivot immediately to **why technologists matter**: *"You can't manage what you can't measure."* Society is asking farmers, developers, and councils to restore nature — yet most biodiversity data is still collected by sending a specialist into a field for a few days every 6 months.
  * **The core thesis** (Vuilliomenet, Jones & Wilson, *MEE*): *"Many ecological decisions are slowed by the **gap between collecting and analysing** biodiversity information."*

### Slide 4: *"The Biodiversity Data Paradox"*
* **On-slide visual:** Clean custom SVG diagram contrasting *"Too much raw data (weeks/months of lab backlog)"* vs. *"Too little usable insight across space & time"* alongside the sequential *"Collect → Upload → Analyse"* delay loop.
* **Talking points:**
  * Automated recorders and camera traps were meant to fix human survey limits — instead, they created a **"data deluge"**: billions of recordings and images that far outstrip manual analysis.
  * In a workshop we ran with over 30 ecologists, park managers, and land owners (*Shazam for Bats*), practitioners described a striking **data paradox**:
    * **Too much data** after a survey to process in a timely way (weeks or months of lab backlog — some recordings never get analysed at all).
    * **Yet too little data** across time and space to know whether conservation or land-management actions are actually working.
  * Some ecologists candidly described the resulting advice to land managers as *"little more than guesswork."*
  * Meanwhile, monitoring capacity globally is heavily concentrated in Europe, North America, and Australia — leaving many of the world's most biodiverse regions under-monitored.

---

## Act 2 — What Is the Problem We Are Focusing On? (~4 min)

### Slide 5: *"Zooming in: Bioindicators on a working farm"*
* **On-slide visual:** Two-column visual defining **Bioindicators** with a clean 24-hour clock arc showing:
  * **Birds — Continuous 24-Hour Monitoring** (green ring all the way round: diurnal songbirds at dawn & afternoon **plus** nocturnal birds such as **Tawny Owls** overnight; 208 British species).
  * **Bats — Automatic Dusk-to-Dawn Monitoring** (purple arc dynamically expanding and contracting with astronomical sunset & sunrise across the seasons; 17 British species).
* **Talking points:**
  * Define **bioindicator** plainly: a species (or group of species) whose presence, abundance, and behaviour act as a living barometer of wider ecosystem health.
  * We listen for **two complementary acoustic groups** across the same land:
    * **Birds — monitored 24 hours a day:** capturing everything from the dawn chorus and daytime farmland birds through to nocturnal species such as **Tawny Owls** calling through the night.
    * **Bats — automatically triggered from dusk to dawn:** the ultrasonic detector switches on and off dynamically using astronomical sunset and sunrise times for Yeo Valley's coordinates, tracking the changing seasons automatically from short summer nights to long winter nights.
  * **Why a working farm (not just a nature reserve)?** Most UK land is agricultural. Measuring how food production and wildlife coexist on a real commercial farm is where continuous monitoring has the greatest practical impact.

### Slide 6: *"From London's Olympic Park to Somerset — via a North London allotment"*
* **On-slide visual:** Three-step visual evolution strip:
  1. **2017–2021 — Queen Elizabeth Olympic Park (*Shazam for Bats*):** Echo Box on a lamp post (`ShazamForBats2021clean.pdf`, Fig. 1) — **15 boxes**, mains power, park Wi-Fi, bats only.
  2. **The Engineering Bridge — North London Allotment:** Test/Setup dashboard view (`assets/09-test-setup-devices.png`, where Ring-necked Parakeets give away the urban test rig) — where solar charging, cellular modems, and firmware get soak-tested locally before a 3-hour drive to Somerset.
  3. **2025–2026 — Yeo Valley (`acoupi`):** Solar Acoupi UNO Q in a Somerset pasture (`data/assets/img/UNOQ-14-YV.jpeg`) — **12 live now + 3 about to go out = 15 solar nodes for 1 full year**, monitoring birds (24h) and bats (dusk–dawn).
* **Talking points:**
  * **Act I (*Shazam for Bats*, 2017–2021):** 15 "Echo Box" smart bat sensors mounted 4 metres up on lamp posts in Queen Elizabeth Olympic Park.
    * Planned for 3 months; park stakeholders kept them running for **over 4 years**.
    * Logged **300,000+ bat calls** in 4 months (avg 7,000/night, peak 20,000+).
    * Revealed two surprises: artificial roosts under a bridge worked (~90% of nightly calls at Sensor 7), and a **huge unexpected October hunting spike** occurred after traditional September surveys stop.
  * **The Leap to Yeo Valley:** Olympic Park had **mains electricity on lamp posts** and **free park Wi-Fi**. A rural farm in Somerset has neither.
  * **Keeping the field honest:** Today we have **12 solar units live on Yeo Valley**, with **3 more about to go out** to hit **15 deployed for 1 full year** — backed by a **test unit on an allotment in North London** (kept strictly separated on the dashboard so urban parakeets never pollute Somerset farm metrics!).

### Slide 7: *"The project in one sentence"* *(Anchor Slide)*
* **On-slide visual:** High-contrast statement slide with subtle acoustic waveform SVG backdrop.
* **On-slide quote:**
  > *"Fifteen solar-powered listening computers across a working organic farm that identify birds around the clock and bats from dusk to dawn on the spot — turning continuous soundscapes into a live picture of ecosystem health."*

---

## Act 3 — What Are the Technical Building Blocks? (~6 min)

### Slide 8: *"The physics wall that forces Edge AI"*
* **On-slide visual:** Custom SVG compression graphic:
  * **Raw 192 kHz ultrasonic audio:** **~1.4 GB / hour ≈ 33 GB / day per node** (**~500 GB / day** across a 15-node estate)
  * **→ On-device Edge AI →**
  * **Compact detection metadata:** **kilobytes / day** (in Olympic Park, 180 GB/day shrank to **2.1 MB/day** — an ~85,000× reduction).
* **Talking points:**
  * Bats echolocate between **20 kHz and 120 kHz** — far above human hearing (~20 kHz) and ordinary microphones.
  * Continuous 192 kHz ultrasonic recording generates **~33 GB/day per sensor** — nearly **half a terabyte every single day** across 15 nodes.
  * Streaming ~500 GB/day over rural 4G or low-power radio on a small solar panel is physically and financially impossible.
  * **The core design rule:** **"Don't stream the sound — stream the decision."**
  * Define **Edge AI** plainly: running the AI model **directly on the small computer attached to the microphone in the field**, not in a distant data centre.
  * Bonus (**BLERP** — Bandwidth, Latency, Economic cost, Reliability, **Privacy**): incidental human voices on public footpaths never need to leave the device.

### Slide 9: *"Where this sits in the Edge AI landscape"*
* **On-slide visual:** Clean custom SVG 4-tier architectural ladder adapted from **Vuilliomenet, Jones & Wilson (*MEE*, Fig. 5 / Table 2)** (synthesising **82 studies, 2017–2025**, annual papers growing from 3 to 19):
  1. **Type I — TinyML (MCUs):** ultra-low power, single-taxon / rare event (e.g. illegal logging chainsaws, mosquitoes).
  2. **Type II — Edge AI on Single-Board Computers (SBCs):** multi-species deep learning + real-time telemetry — **Acoupi / Yeo Valley sits here**.
  3. **Type III — Distributed Edge AI:** low-power MCU nodes feeding a local SBC gateway for landscape-scale fusion.
  4. **Type IV — Cloud AI:** send raw data to remote servers for heavy retrospective analysis.
* **Talking points:**
  * Across 82 ecological Edge AI studies, there is **no single "best" architecture** — every system negotiates trade-offs between **compute, battery life, cost, and connectivity**.
  * Yeo Valley needs **multi-species classification** across 208 birds and 17 bats, placing it firmly in **Type II** on solar-powered compact Linux hardware.
  * **Holistic co-design:** Hardware, AI models, wireless links, and energy budgets are tightly coupled — optimising one constrains all the others.

### Slide 10: *"Inside a Yeo Valley node: Turning sound into vision"*
* **On-slide visual:** Two-column visual:
  * Left: Field installation photo (`data/assets/img/UNOQ-14-YV.jpeg`) with clean callouts (Solar panel + battery, IP-rated enclosure, UltraMic 192 kHz microphone, Arduino UNO Q Linux computer + 4G/LoRaWAN radio).
  * Right: Audio waveform → **Spectrogram** (bright bat "hockey-stick" curves) → **BirdNET & BatDetect2** neural networks → `{ species: "Soprano pipistrelle", confidence: 0.92 }`.
* **Talking points:**
  * **The core trick of modern bioacoustic AI:** turning a *sound* problem into an *image* problem.
  * Every 3-second clip becomes a **spectrogram** — a frequency-over-time heatmap where bat calls stand out as bright **"hockey sticks"** and birdsong forms distinctive visual motifs.
  * Computer-vision-style neural networks — **BirdNET** (birds, 24h) and **BatDetect2** (bats, dusk–dawn) — run directly on-device via our open-source Python framework **`acoupi`** (Vuilliomenet et al., 2025).
  * *Practical engineering detail:* Temporary audio buffers live in a **RAM disk (`/run/shm`)** so continuous 3-second recording doesn't wear out the SD card.

### Slide 11: *"The Two-Tier Pipeline: Cheap live metadata + rich audio on demand"*
* **On-slide visual:** Crisp custom SVG 4-stage pipeline diagram:
  1. **Sense & Infer (Field):** Solar Acoupi UNO Q runs BirdNET + BatDetect2 locally.
  2. **Tier 1 — Live Metadata:** Tiny JSON/binary payloads (species ID, confidence, hardware heartbeat) over **4G / LoRaWAN / Wi-Fi** → **MQTT** → **InfluxDB**.
  3. **Tier 2 — Full Audio & Spectrograms:** 3-second `.wav` clips + `.png` spectrograms stored locally and synced to **S3 cloud object storage**.
  4. **Reunite & Explore (`yeo.cetools.org`):** Dashboard dynamically matches live detections to S3 recordings via a **±4–5 second sliding time window**.
* **Talking points:**
  * **"Cheap continuous pulse always; rich audio evidence when you need to check."**
  * Resolves the classic *Shazam for Bats* tension: ecologists need verifiable audio for rare or surprising detections, while networks cannot stream raw audio 24/7.

---

## Act 4 — What Data Science Does That Allow Us To Do? (~8 min)

### Slide 12: *"Spatial Data Science: Designing a statistically valid farm grid"* *(NEW — CASA Core!)*
* **On-slide visual:** Extracted **Figure 3** from `Edge Sensor Deployment.pdf` (the 250 m × 250 m stratified sampling grid overlaid across Yeo Valley Farm's land-use map!) alongside a clean habitat allocation table:
  * **250 m × 250 m grid**, random stratified placement near cell centroids across **5 land-use types (target 15 stations)**:
    * **Dairy pasture** (3 sites: S1–3)
    * **Permanent pasture** (S4–6)
    * **Wood pasture** (3 sites: S7–9)
    * **Ancient woodland** (S10–12)
    * **Arable** (new! S13–15 — added after Yeo Valley farm team feedback)
* **Talking points:**
  * For a **CASA** audience, *where* you place 15 sensors matters just as much as the AI running inside them. You cannot just bolt sensors wherever mobile signal is easiest or fences look convenient — that creates spatial bias.
  * Working with UCL CBER ecologists and Yeo Valley's farm team, we divided the estate into **250 m grid cells** and used **random stratified sampling** across distinct habitats, placing each node as close as possible to the cell centroid.
  * **Real-world co-design + spatial control:** The original 12-site AudioMoth baseline covered 4 habitats (dairy pasture, permanent pasture, wood pasture, ancient woodland). Yeo Valley's farmers flagged that **arable fields** were a crucial missing piece — so we redesigned the allocation (scaling to 15 sites) while actively controlling for spatial confounders like **elevation (218 m vs 250–258 m)** and **tree cover within 125 m (1.6–3.8% vs 23.5%)** to keep statistical comparisons clean!
  * This lets us run true **spatial comparative analyses** — e.g., contrasting dairy pasture vs. wood pasture vs. ancient woodland vs. arable across the full seasonal cycle.

### Slide 13: *"Temporal Data Science: Reading the 24-hour pulse of the farm"*
* **On-slide visual:** High-resolution screenshots from `yeo.cetools.org` (`assets/01-dashboard-overview-timeline.png` & `assets/03-diurnal-nocturnal-profile.png`):
  * **Species Activity Timeline** with astronomical sunset-to-sunrise nocturnal shading (`Astral`) + KPI banner (**3,826 high-confidence detections**, **79 species**, **86.5% mean confidence**, top species **Tawny Owl** in one November 2026 week).
  * **24-Hour Activity Profile** showing green bird activity across all 24 hours (peaking at dawn & late afternoon, with Tawny Owls overnight) and purple dusk-to-dawn bat activity.
* **Talking points:**
  * Combining spatial stations with continuous time-series streams lets us observe ecological rhythms directly.
  * Look at that mid-November 2026 week: **Tawny Owl** tops the 24-hour bird detections through the night, songbirds pulse sharply at dawn and late afternoon, and at dusk (~17:00 UTC in November!) the bat detector logs **Soprano pipistrelle**, **Daubenton's bat**, and even the conservation-priority **Lesser horseshoe bat** (*Rhinolophus hipposideros*) — long after traditional summer surveys have ended.

### Slide 14: *"Transparency over black boxes: Confidence, guilds & false positives"*
* **On-slide visual:** Screenshot of Species Leaderboard + Sidebar Controls (`assets/02-species-leaderboard-diurnal.png` showing the **Confidence Threshold slider** and the **"Hide Spotted Crake (ID 238)"** toggle).
* **Talking points:**
  * In our stakeholder workshops, ecologists asked the sharpest question about AI: **"How do we trust a black box?"** (Many require >85% confidence before using automated IDs.)
  * Our dashboard keeps uncertainty front and centre: users tune the **confidence slider**, inspect **max & mean confidence** per species, and slice data by **ecological guilds** (Pipistrelles, Horseshoe bats, Myotis, Warblers, Thrushes, Raptors & Owls).
  * **Honesty about AI artefacts:** In Olympic Park, visualising hourly data exposed "daytime bats" that were actually **gardening equipment / strimmers**. At Yeo Valley, BirdNET occasionally triggers a known false positive (*Spotted Crake*, ID 238) — surfaced via an explicit toggle rather than hidden.

### Slide 15: *"Hearing the unhearable"* *(HERO INTERACTIVE DEMO)*
* **On-slide visual:** **Live embedded Web Audio API Spectrogram & Ultrasonic Bat Player** right inside the Reveal.js slide!
  * Full-width spectrogram (`data/UNOQ/20260531/interesting/20260601_030053.png`) showing bright golden-orange ultrasonic bat "hockey-stick" sweeps across 25–65 kHz, overlaid with a clean **20 kHz human-hearing threshold line**.
  * **Animated vertical playhead** sweeping smoothly across the spectrogram in exact sync with audio playback.
  * Interactive speed controls (**1.0× Real-Time [Inaudible]** | **0.25×** | **0.1× Time-Expanded [Audible]**) powered by Web Audio API (`AudioBufferSourceNode` with pitch preservation disabled) — **100% offline, zero Wi-Fi risk**.
* **Talking points:**
  * Bat echolocation sits at **20–120 kHz** — completely above human hearing. Look at the y-axis on this 3-second recording: every bright orange "hockey stick" sits above 25 kHz — total silence to our ears.
  * **The browser physics trap:** Standard HTML5 `<audio>` players *preserve pitch* when slowed down — so slowing a 45 kHz bat call to 0.1× keeps it stuck at 45 kHz (still silence!).
  * By using the **Web Audio API with pitch preservation turned off**, slowing playback 10× drops the pitch 10× — a 45 kHz call becomes a crisp, audible **4.5 kHz** chirp.
  * **Demo cue:** *"Play 1.0× first (silence) → switch to 0.1× and watch the playhead cross each bright hockey stick as you hear the bat echolocate."*

### Slide 16: *"Data science on the sensors themselves (Honest field engineering)"*
* **On-slide visual:** Split view: **24-Hour × Day Operational Activity Heatmap** (`assets/06-tab-operational-heatmaps.png`) + **Active Node Satellite Map** (`assets/07-tab-map-view.png`).
* **Talking points:**
  * In ecology, **absence of evidence is not evidence of absence**. If a sensor goes quiet on Tuesday night, did the bats disappear — or did winter cloud cover drain the solar battery?
  * Every node streams its own health telemetry (**CPU, free RAM, `/run/shm` space**) and feeds a **24-hour × calendar-day Operational Matrix** (green = reporting, red = silent) with exact uptime percentages.
  * Directly addresses a major reproducibility gap in our *MEE* review of 82 studies: **fewer than half report energy consumption, and only a third report duty cycles**.

---

## Act 5 — What Are We Hoping to Find? (~3–4 min)

### Slide 17: *"What our spatial deployment can — and cannot — answer"*
* **On-slide visual:** Three-tier scientific scope graphic drawn directly from `Edge Sensor Deployment.pdf` (Page 4) — a refreshing display of methodological rigour:
  * **Directly answerable now (1-year, 15-site grid):**
    1. **Habitat differences:** How bird & bat community composition and wintering waders differ across all 5 land uses (strongest contrast: dairy vs. wood pasture).
    2. **Species occurrence & phenology:** Seasonal arrival, peaks, winter activity, and "dark-hour" surprises across the year.
  * **Answerable by fusing farm records (Next step):**
    3. **Livestock movements & grazing rotations** — overlaying cattle movement logs with acoustic shifts.
    4. **Cutting & harvesting schedules** — tracking wildlife responses to silage cuts and arable harvesting.
  * **Honest boundary (Cannot answer yet):**
    5. **Fine-scale arable crop & field-size effects** — would require denser replication across varied crop geometries.
* **Talking points:**
  * Good spatial data science knows both what its sampling design *unlocks* and where its statistical power stops.
  * Over the coming year with all 15 nodes live, our primary prize is a **year-round baseline comparing 5 farm habitats** — and by layering in Yeo Valley's own cattle-grazing and harvesting calendars, we can start linking day-to-day farm management to real wildlife signals (always paired with classifier validation for priority species).
  * Beyond acoustics alone: the next platform phase fuses bioacoustics with **weather stations, soil moisture probes, microclimate sensors, and on-demand camera feeds** — and moves from *"who is here?"* to **behaviour** (feeding buzzes, alarm calls, foraging success).

### Slide 18: *"Open scientific & ethical questions ahead"*
* **On-slide visual:** Clean 4-card grid ("The Honest Frontier" from *MEE* Review §4.2–4.3).
* **Talking points:**
  1. **Model drift in the wild:** Lab benchmarks ≠ field accuracy across rain, wind, seasons, and shifting ambient noise.
  2. **Irreversible data retention:** When an edge node discards "noise", it may discard signals future models or studies would value.
  3. **Environmental footprint of sensing hardware:** Solar panels, batteries, and electronics carry their own embodied carbon and e-waste risks.
  4. **Privacy & sensitive species governance:** Edge filtering protects human privacy on footpaths, *while* open coordinates of rare species (like horseshoe bats) require careful data stewardship.

---

## Act 6 — What Call to Action Does This Create? (~3 min)

### Slide 19: *"What should we do next?"* (A 4-Step Call to Action)
* **On-slide visual:** Clean 4-step ascending progression.
* **Talking points:**
  1. **Listen differently:** The landscapes around us — parks, farms, woodlands — are broadcasting continuous ecological data, especially in the hours and seasons we rarely notice.
  2. **Monitor where decisions are actually made:** Put continuous, statistically designed sensor networks in **working landscapes** (farms, estates, urban green corridors), not only remote nature reserves.
  3. **Co-design across disciplines & share openly:** The bottleneck is no longer just training a neural network — it is **ecologists, spatial data scientists, engineers, and land managers** working together, using open-source tools (`acoupi`), and transparently reporting hardware, duty cycles, and field accuracy.
  4. **Explore, collaborate & scale:** Visit **`yeo.cetools.org`**, inspect the open code (`github.com/ucl-casa-ce/yeo-acoupi`), and talk to **UCL CASA Connected Environments Lab** if you have a site, dataset, or land-management question ready for continuous sensing.

### Slide 20: *"Back to the yogurt"* *(Closing Slide + Q&A)*
* **On-slide visual:** Return to the opening Somerset landscape & 24-hour acoustic motif, with clean links (`yeo.cetools.org`, `github.com/ucl-casa-ce/yeo-acoupi`, `d.j.wilson@ucl.ac.uk`).
* **Closing line:**
  > *"Next time you pick up a pot of yogurt, think about the invisible 24-hour chorus behind it — wrens at dawn, tawny owls at midnight, horseshoe bats at dusk in November. For the first time, working landscapes can tell us how they're doing in real time. The challenge now isn't whether we can listen — it's what we choose to do once we hear."*

---

## Optional Reveal.js Vertical Drill-Down Slides (Q&A / Deep-Dives)

* **Under Slide 9 (`9.1`):** *MEE Review Bibliometrics* — 82 studies (2017–2025), modalities (35 vision, 32 acoustic, 7 tracking), hardware platforms, and the global geographic research gap.
* **Under Slide 10 (`10.1`):** *Rural Connectivity Economics & "Apollo 13" Recovery* — ~92% hourly 4G TCP/TLS overhead (daily batching saves ~157 MB/yr/node), EU868 LoRaWAN 1% duty-cycle physics, and remote-only recovery testing from Olympic Park.
* **Under Slide 17 (`17.1`):** *Multi-Modal Expansion Blueprint* — extending the platform beyond bioacoustics to weather stations, multi-depth soil moisture profiles, urban heat island (UHI) transects, and on-demand WebRTC (`go2rtc`) wildlife cameras.
