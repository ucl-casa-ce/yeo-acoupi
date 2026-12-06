# Presentation: Edge AI, Yogurt + Bioindicators of Ecosystem Health

Reveal.js presentation for UCL Bartlett CASA (general audience, 25–30 minutes + Q&A), styled as an **[iA Presenter](https://ia.net/presenter)–inspired minimalist template** following [Doing Presentations](https://gilest.org/doingpresentations/): pure `#ffffff` / `#111111` canvases, generous negative space, edge-to-edge 50/50 split visuals, quiet hairline rules, zero cards/boxes/pills/bullets/emojis, and full talking points tucked in Speaker View.

## How to Run Locally

Because the interactive ultrasonic bat audio player on **Slide 23** loads 192 kHz `.wav` recordings via the Web Audio API (`fetch`), serve this folder over a local HTTP server rather than opening `index.html` via `file://`:

```bash
cd about
python3 -m http.server 8000
```

Then open **`http://localhost:8000`** in Chrome, Safari, or Firefox.

## Presenter Shortcuts

* **Arrow Left / Right**: Move through the **30 main horizontal slides** (~50 s/slide for a 25–30 min talk).
* **Arrow Down**: Open optional Q&A deep-dive slides (under **Slide 15** [MEE review stats], **Slide 16** [rural IoT realities], and **Slide 26** [multi-modal sensing]).
* **`S`**: Open Reveal.js **Speaker View** (timer, next-slide preview, and full spoken talking points).
* **`O`**: Toggle slide overview grid.
* **`F`**: Full-screen presentation mode.

## Template Layout Classes (Easy to Edit in `index.html`)

Open **[`layout-demo.html`](layout-demo.html)** (at `http://localhost:8000/layout-demo.html`) to preview every layout class live — press **`S`** in Speaker View to view copy-paste HTML snippets for each template:

* `ia-cover` — Full-bleed background photo + clean white type in the lower-left.
* `ia-statement` — Pure white or black canvas with one bold headline or giant figure.
* `ia-split` — Signature 50/50 split: quiet text on the left, edge-to-edge photo/map on the right (add `.contain` for maps/charts).
* `ia-media` — One short heading + large borderless screenshot, chart, or SVG diagram.
* `ia-columns` — 2, 3, or 4 open typographic columns (`.ia-cols-2`, `.ia-cols-3`, `.ia-cols-4`) separated only by a thin top hairline rule (no cards or boxes).
* `ia-demo` — Matte-black interactive Web Audio API bat spectrogram player.
