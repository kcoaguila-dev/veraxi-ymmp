---
name: thumbnail-design
description: >-
  High-CTR YouTube thumbnail design, curiosity-gap visual storytelling, and
  HTML/CSS + Playwright rendering workflow for veraxi-ymmp. Use whenever
  designing, auditing, or regenerating project thumbnails or packaging variants.
---

# Thumbnail Design & High-CTR Packaging Protocol

This skill governs thumbnail composition, copywriting, visual QA, and rendering for `veraxi-ymmp`. It operationalizes Reddit creator consensus (`r/NewTubers`, `r/PartneredYoutube`, `r/Thumbnails`) and mined rival outlier benchmarks (`artifacts/corpus/patterns.json`).

---

## 1. Core Design Principles (Fail-Closed)

1. **Strict 3-Element Rule:**
   Every thumbnail must contain **at most 3 focal elements**:
   - **1 Expressive Character Cutout:** Close-up upper body (`~130%` scale, anchored right, bottom-right timestamp dead-zone clear) with a crisp white sticker outline (`_build_sticker_shadow`) and deep drop shadow.
   - **1 Clear Scene / Visual Contradiction:** Bright, high-contrast real-world photo, official asset/logo, or clean chart divergence (`rival_fullbleed` via `veraxi_ymmp/graphics/thumbnail_html.py`).
   - **1 Colossal 2-Line Headline (`<= 12` chars total, `~8` ideal):** Tilted (`-2.5deg` to `-3deg`) multi-rim gradient Fukuro-moji (`Noto Sans JP` 900) in white/silver (Line 1) + yellow-to-orange (Line 2).
2. **Curiosity Gap > Stating the Conclusion (Zero Naked Numbers):**
   - **Never** summarize the ending or paste the YouTube title onto the thumbnail.
   - **Never** put naked numbers without context on a thumbnail (e.g., `15兆円→0円` with no label leaves viewers confused about *what* dropped to 0). Put contextualized numbers in the **YouTube Title** (`15兆円溶かして介入0円…`) and keep the **thumbnail text** 100% self-explanatory in 0.2s (e.g., `利上げしたのに / なぜ円安！？`).
3. **Zero UI Clutter / Zero Text-on-Text:**
   - **Banned:** Corner pill badges (`【完全解説】`, `• 15兆円 → 0円`), floating SaaS-style rounded boxes, or using a text-heavy B-roll PowerPoint slide (`broll/slide_*.png`) as a thumbnail background.
   - If a background photo is busy, apply a bottom-left dark radial/linear scrim and high-contrast color grading (`contrast(1.24) saturate(1.25)`), never a muddy gray wall.
4. **Zero AI-Generated Images:**
   - Per `AGENTS.md`, never use `image-generator` or AI illustrations for thumbnails. Use real-world photos (e.g., Wikimedia Commons / official press photos), official brand logos, or programmatic SVG chart overlays.

---

## 2. Title ↔ Thumbnail 1–2 Punch & Hook-First Rule

1. **Hook-First Titles (`prefer_hook_first: true`):**
   - Put the shock metric or curiosity hook in the **first 20 characters** (`15兆円溶かして介入0円…`).
   - Place `【ずんだもん解説】` at the **end** of the YouTube title (or omit it), never at the front where it wastes mobile screen width.
2. **Zero Verbatim Duplication:**
   - The thumbnail sparks the emotional/visual question; the title supplies the entity, context, and stakes.
3. **Opening Click Confirmation:**
   - Ensure the thumbnail's shock metric or contradiction is explicitly addressed within the first 15 seconds (Cuts 0–6) of `dialogue_raw.md`.

---

## 3. Rendering & Visual QA Workflow

1. **Choose the Proven Layout (`comic_split` vs `rival_fullbleed`):**
   - **`comic_split` (Default for Myth-vs-Reality / High-CTR Story):** Modeled after 500k–1.37M view `ずんだもん解説` outliers:
     - Top black band (`title_line1`): Red-gradient + white-outlined drama hook (e.g., `日銀利上げを信じた結果…`).
     - Left panel (`eyebrow_text`): Bright/hopeful scene + excited Zundamon + green-bordered speech bubble (`利上げで円高なのだ♪`).
     - Center: Green → Yellow → Red arrow.
     - Right panel (`stat_callout`): Dark crimson scene + horrified/sad Zundamon + red-bordered speech bubble (`物価高が止まらないのだ…`).
   - **`rival_fullbleed` (Single-Scene Shock):** Bright real-world photo (`bg_path`) + right-side Zundamon + bottom-spanning `#FFFFFF` + `#FFD400` Fukuro-moji (`title_line1` / `title_line2`).
2. **Configure `thumbnail_config.json`:**
   - Set `"layout": "comic_split"` (or `"rival_fullbleed"`), both rendered via `veraxi_ymmp/graphics/thumbnail_html.py` (Playwright).
   - Provide a clean, text-free `"bg_path"` (relative to the project directory, e.g., `"assets/boj_bg.jpg"`).
   - Keep `"badge": ""` empty (and for `rival_fullbleed`, keep `"stat_callout": ""` empty).
2. **Render & Generate 3 A/B Variants:**
   ```bash
   python -m veraxi_ymmp.app.cli thumbnail projects/<slug>/
   python -m veraxi_ymmp.app.cli thumbnail projects/<slug>/ --packaging
   ```
3. **0.5-Second Mobile Glance Audit (Mandatory):**
   - Inspect `projects/<slug>/thumbnail.png` via `read_file`.
   - Verify:
     - Are the character's eyes/emotion and all headline characters immediately legible at small mobile size?
     - Is the bottom-right timestamp dead-zone clear?
     - Is there zero text overlap, zero clipping, and zero generic UI box clutter?
   - If any check fails, iterate on `thumbnail_config.json` / `thumbnail_html.py` and re-inspect before handoff.


---

## 4. Rival-Grade Split & Bust-Up Character Anchoring (YouTube `Experiments`)

1. **Bust-Up Bottom-Edge Anchoring (Never Float Full-Body Characters):**
   - Anchor mascot stickers (`ずんだもん`) cleanly as a **bust-up / half-body crop flush against the bottom-right edge** with a white sticker outline (`stroke_width=10`). Never float a full-body character with visible feet in mid-frame.
2. **True Entity Contrast & Bright Photos:**
   - In `A vs B` split thumbnails, display **Entity A's real photo on the left** and **Entity B's real photo on the right** (never two photos of the same entity).
   - Keep real-world photos **bright and un-muddied** (`brightness ~0.72–0.88`, no heavy red/green color wash over faces).
3. **3-Variant YouTube `Experiments` Package:**
   - Always prepare 3 distinct `< 2 MB` variants (`1280x720`) for YouTube Studio `Experiments`:
     - **A (`Before → After` hardware/result split)**
     - **B (`Entity A vs Entity B` split with concrete irony speech bubbles)**
     - **C (`カカチャンネル` full-bleed real photo + top brand title + bottom yellow/red-outline hook)**
