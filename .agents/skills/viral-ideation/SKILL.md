---
name: viral-ideation
description: >-
  Packaging-first, outlier-driven topic selection and reach gate for veraxi-ymmp.
  Use at Step 0 BEFORE editorial-dossier or scripting to mine converging demand
  signals, score Broad-to-Niche reach, design 3-split thumbnail + title pairs,
  and reject low-ceiling topics before spending NotebookLM or render cycles.
---

# Viral Ideation & Packaging-First Gate (Step 0)

This skill governs **what video to make** before entering `editorial-dossier` (Step 1) and `script-hygiene` (Step 2). It operationalizes proven creator patterns (Outlier Analysis, Packaging-First Co-Design, Demand Convergence, and Grill-Me Rejection) inside `veraxi-ymmp`.

---

## 1. Demand & Outlier Mining (Zero-Guesswork Input)

Never brainstorm topics from scratch. Pull grounded signals first:

1. **Run Multi-Source Discovery:**
   Use `discover_topics()` in `veraxi_ymmp/editorial/topic_discovery.py` (or the Studio Rival Radar tab) across:
   - `rival_outlier` (local `corpus.json` mined via `veraxi-ymmp corpus` / `outlier_corpus.py`, `>= 3.0x` `ratio_vs_mean`)
   - `youtube_suggest` (live viewer search intent)
   - `reddit` + `hackernews` + `google_news` (active friction, controversy, and breaking filings)
2. **Prioritize Converging Signals:**
   Prefer candidates where `len(convergence_sources) >= 2` (e.g., an outlier pattern or YouTube Suggest query that is *also* spiking on Reddit/HN/News).

---

## 2. The 4-Gate Reach & Packaging Filter (Fail-Closed)

Before committing any topic to `veraxi-ymmp ideate`, force it through these 4 gates. **If a topic fails 2 or more gates, kill or re-angle it immediately.**

### Gate 1: Broad-to-Niche Bridge
- **Question:** *Why would someone outside our core subscriber base click this?*
- **Rule:** Translate technical/financial jargon into a universal human stake (hidden cost, systemic failure, David-vs-Goliath upset, or myth debunked).
- **Example:** *"TSMC N2 yield ramp"* (narrow) → *"Why Apple's Next Chip Could Cost More—and Who Actually Pays"* (broad bridge).

### Gate 2: Conflict Archetype Lock
Map the candidate to the **highest-CTR** archetype from `editorial-dossier`:
- `post_mortem` — Anatomy of a failure, outage, recall, or collapse.
- `myth_vs_reality` — Popular hype vs. primary-source math.
- `david_vs_goliath` — Underdog/disruptor vs. incumbent giant.
- `gold_rush` — Hype wave vs. physical/economic bottleneck.

### Gate 3: 3-Split Thumbnailability (Before Scripting)
Per `AGENTS.md` graphics rules, you must be able to sketch the thumbnail **before** writing Cut 0:
- **Zero AI-Generated Images:** Only official brand logos (`*logo*.png`), verified real-world/filing/IR screenshots, or dark-slate data graphics.
- **3-Split Composition:** Hero character cutout + high-contrast visual contrast (e.g., red vs. slate metric, broken vs. intact) + **max 3–5 Japanese words** on the headline.
- **Timestamp Dead-Zone:** Bottom-right corner kept clear.
- If the concept cannot be expressed visually in < 5 words, the idea is too abstract.

### Gate 4: Temporal & Primary-Source Verifiability (2026 Anchor)
- **Current Year Anchor:** **2026**. Reject stale 2023–2025 topics unless framed explicitly as a historical post-mortem.
- **Primary Source Check:** Confirm at least 2 verifiable primary documents (10-Q/10-K, court filing, RFC, post-mortem report, or official benchmark) exist for Step 1.5 NotebookLM ingestion.

---

## 3. Packaging Output Contract (3 Angles Before Commitment)

For the winning topic, output a concise **Packaging Brief** with 3 competing Title + Thumbnail pairs before running `veraxi-ymmp ideate`:

| Variant | Hook Psychological Trigger | Title (Japanese, <= 38 chars) | Thumbnail Visual + <= 5-Word Overlay |
|---|---|---|---|
| **Curiosity** | Information gap / hidden mechanism | ... | ... |
| **Result** | Hard scale / concrete outcome | ... | ... |
| **Loss** | Risk / mistake / hidden cost | ... | ... |

Select the strongest variant, then hand off directly to `veraxi-ymmp ideate "<Topic>" --archetype <archetype>` and `.agents/skills/editorial-dossier/SKILL.md`.
