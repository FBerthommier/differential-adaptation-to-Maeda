# Demos — auditory-feedback adaptation on timit-to-maeda

Four standalone HTML pages (plus this portal) that replay, piece by
piece, the closed-loop speaker study and its reading through
Berthommier's coordination model. **Everything runs offline in
`file://`**: no CDN, no framework, no `fetch()` — all data and audio
are embedded as `assets/data_*.js` (`window.DATA = {...}`) and
`assets/audio_*.wav`, precomputed by the real engine.

## How to open

Double-click `index.html` (or any page) — a browser is enough, no
server needed. Recommended: Chrome, Edge or Firefox, any recent
version. Keyboard: `space` = play/pause, `&#8592;`/`&#8594;` = acts (or
&plusmn;5 s seek). With `prefers-reduced-motion` set, every animation
starts paused (press Play when ready). Audio clips are synthesized by
VLAM, 20 kHz, normalized to &minus;3 dBFS.

| Page | What it shows |
|---|---|
| `showcase.html` | The vitrine: a 45 s cinematic run in 4 acts — tract, +125-mel shift, adaptation (26.9%), manifold reading — with synchronized audio. |
| `experiment.html` | Simulations A–D at &kappa;* = 25,154 (protocol 30/30/90/30), the &kappa; calibration sweep, the gap-score table 158.9 &rarr; 27.5. |
| `levels.html` | Feedback at the parameter level (7 DOF) vs the polar level (2 DOF): identical signatures, discriminating E4 transfer. |
| `manifold.html` | Projection of every produced vector on Berthommier's coordination disk: tangential rotation, &rho; frozen, ellipses traversed. |

## Files

```
demos/
├── index.html                  portal (cards + credits)
├── showcase.html               vitrine (4 acts, ~45 s, audio)
├── experiment.html             simulations A–D + calibration + score
├── levels.html                 polar vs parameters + E4 transfer
├── manifold.html               coordination manifold + feedback path
├── generate_assets.py          the generator (see below)
├── gen_log.txt                 log of the last generation run
├── screenshots/                captured stills of the showcase (4 acts)
└── assets/
    ├── shared.css / shared.js  theme, canvas helpers, playback clock,
    │                           controls, bipolar gauges, audio pool
    ├── data_experiment.js      31 KB  sims A–D, calibration, gap score
    ├── data_manifold.js        40 KB  cycle, ellipses, per-trial path
    ├── data_tract.js           67 KB  exact VLAM sagittal contours
    ├── data_levels.js          4 KB   7-DOF vs 2-DOF loops + E4
    ├── data_audio.js           1 KB   clip index
    └── audio_*.wav             7 clips (see mapping below)
```

All `data_*.js` are far below the 2 MB budget; no subsampling was
needed (every trial of every simulation is included).

## Data provenance

`generate_assets.py` (run with the project venv314 interpreter) sets
`TIMIT_TO_MAEDA_HOME`, imports `feedback` from the patch engine, and
replays everything with fixed seeds:

- Simulations A–D: `ClosedLoopSpeaker` + `run_article_protocol`,
  seeds 1/2/3/4, &kappa;* = 25,154, &plusmn;125 mels on F1 — the exact
  calls of `scripts/02b_simulations_lambda25154.py`.
- Manifold: least-squares projection of every produced 7-parameter
  vector onto the affine disk &Omega; + u&middot;**G** + v&middot;**H**
  (clipped to the unit disk), with **G**/&Hsc;; from the synthSYL `CO`
  matrix (&Psi;&#8321; amplitudes, &Omega; = (0,0,0,0.5,0,0.5,0), &Psi;&#8322;
  phases) — the coordination function
  P&#7522; &minus; &Omega;&#7522; = &rho;&middot;&Psi;&#8321;&#7522;&middot;cos(&Psi;&#8322;&#7522; &minus; &theta;).
- Tract: `vlam.evaluate_frame` sagittal contours (58 points), in the
  display convention of `vlam.plot_vocal_tract` (scaled by /29.5,
  re-anchored on point 55). These are exact, not approximated.
- Measurement windows follow the engine's convention: means over the
  last 10 hold trials (hold row) and first 10 washout trials
  (after-effect), exactly as in the engine's own scripts.
- Polar twin loop (levels page): the article's Sec. 3 twin speaker,
  reconstructed here as a passive consumer (`PolarLoopSpeaker` inside
  `generate_assets.py`, documented): bounded least-squares inversion
  (&rho; &isin; [0.05, 1.2]), (3&times;2) Jacobian of
  plant(compute_P), same damped Gauss–Newton step in 2D, same channel,
  LMS, protocol, seeds. Its &kappa;&sc;pol was calibrated on the same
  26.9% target by bisection and landed at **149,766 — the article
  states 150,000**, confirming the reconstruction. Reconstructed
  singular values: 480/130 (article: 479/132).

Nothing in `engine/`, `scripts/` or `reference/` was modified.

## Audio clips and the perturbation mapping

All clips are **VLAM re-syntheses** (20 kHz, &minus;3 dBFS, < 3 s):

| Clip | Content |
|---|---|
| `audio_bed_baseline.wav` | /b&#x025b;d/ plan trajectory, no correction (1.28 s). |
| `audio_bed_heard.wav` | The heard feedback during hold: the plan trajectory plus the **least-norm articulatory step** that raises F1 by +125 mels through the word's own Jacobian, dx = J&#7522;(JJ&#7522;)&#8315;&sup1;&middot;(+125, 0, 0) mels. Components (Maeda units): Jaw &minus;0.22, Body +0.59, Dorsum &minus;0.46, Tip &minus;0.70, LipP &minus;1.19, LipH &minus;0.22, Hy +1.30; realized nucleus shift 495 &rarr; 626 Hz (&asymp; +117 mels; the residual vs +125 is the plant's nonlinearity along the trajectory). No WebAudio post-processing is involved. |
| `audio_bed_hold.wav` | The corrected production at the end of hold: plan trajectory + mean motor correction over the last 10 hold trials. |
| `audio_badigu_{baseline,ramp,hold,washout}.wav` | The phrase "ba di gu" with the motor correction measured at the end of each protocol phase (trials 1, 60, 150, 180). |

## Generated values vs the two reference articles

Values displayed in the pages are **the generated data**, per the
project's tolerance rule. Comparison at the time of generation
(`gen_log.txt`):

**Document 1 — "A Closed-Loop Speaker on the timit-to-maeda Pipeline"**

| Quantity | Generated | Article |
|---|---|---|
| A hold &Delta;F1 / compensation | &minus;33.6 mels / 26.9% | &minus;33.6 / 26.9% &#10003; |
| A washout (after-effect) | &minus;34.7 mels | &minus;34.7 &#10003; |
| A heard at hold | +91.4 mels | &asymp; +91 &#10003; |
| B end-of-hold (&#946;d / g&#949;d / d&#949;d) | &minus;33.6 / +33.4 / 0.0 | &minus;33.5 / +33.6 / &minus;0.0 (&asymp;) |
| B differential | 67.1 mels | 67.1 &#10003; (Zeng 62.17 &plusmn; 6.77, 0.73&sigma;) |
| C residual differential | 0.9 mels | 0.9 &#10003; |
| C per-token hold | &minus;0.4 / +0.4 / &minus;0.0 | the article's text quotes &minus;15.9/&minus;15.0/&minus;15.5 for its own replay; the current engine (and the published v1.0.0 package) produce confluent trajectories around 0 — the demos follow the engine. |
| D sweep (&alpha; = 0&hellip;1) | 0 &rarr; 16.0 &rarr; 26.0 &rarr; 32.8 &rarr; 37.8% | identical &#10003; |
| &kappa; sweep | 8000&rarr;43.9% &hellip; 32000&rarr;23.4% | identical &#10003; |
| Gap score | 158.9 &rarr; 27.5 (ref. theory 192.7) | 158.9 &rarr; 27.8 / 192.7 (&asymp;) |

**Document 2 — "Reading a Closed-Loop Speaker through Berthommier's
Coordination Model"**

| Quantity | Generated | Article |
|---|---|---|
| Plan offset from the disk | 0.303 | 0.30 &#10003; (the consonantal gesture) |
| &rho; of projection | 0.78 &rarr; 0.79 | 0.78 &rarr; 0.79 &#10003; |
| &theta; of projection | 4.29 &rarr; 4.34 rad | 4.29 &rarr; 4.35 &#10003; (&Delta;&theta; = +0.054 vs "+0.05" &#10003;) |
| Distance table (baseline/hold/washout) | 0.303 / 0.387 / 0.390 | 0.355 / 0.392 / 0.376 — baseline matches the "0.30" of the figure caption (&Delta; = plan); the article's summary-table baseline (0.355) uses a definition the reconstruction could not recover; definition used: LS residual to the clipped disk. |
| In-disk correction, tangential share | 96% | 70% — same definition caveat; both readings agree on "predominantly tangential, &rho; frozen". |
| Per-parameter correction (end of hold) | +0.12 / &minus;0.15 / &minus;0.04 / +0.10 / +0.01 / +0.01 / &minus;0.03 | +0.10 / &minus;0.12 / &minus;0.04 / +0.08 / +0.01 / +0.01 / &minus;0.03 — same pattern, ~20% larger (window sensitivity); max = 7.9% of &Psi;&#8321; vs "6.5%" quoted. |
| Polar loop signatures | 26.9% / &minus;34.7 / 66.7 / 0.9 | 26.9% / &minus;34.6 / 66.5 / 0.9 &#10003; |
| &kappa;&sc;pol | 149,766 (calibrated) | 150,000 &#10003; |
| E4 transfer, parameter level | &minus;28.4 / &minus;34.0 / &minus;29.0 (SD 3.1, ratio 0.91) | &minus;23.1 / &minus;27.9 / &minus;24.1 (SD 2.1, ratio 0.74) — same homogeneous pattern, exact per-word mels not reproduced by the reconstruction. |
| E4 transfer, polar level | &minus;69.1 / &minus;14.6 / +9.7 (SD 40.4, range 78.8) | &minus;64.2 / &minus;8.3 / +14.3 (SD 33.0, range 78.5) — same sign-reversing scatter &#10003; |

The &E4; reconstruction details (training window, per-word operating
points) live in `generate_assets.py`; the scientific conclusion is
unchanged: transfer is homogeneous at the parameter level and
sign-reversing at the polar level.

## Credits

- Plant: [timit-to-maeda](https://github.com/FBerthommier/timit-to-maeda)
  (synthSYL + VLAM, MIT license).
- Paradigm: Elie, &#352;imko & Turk (2026), *An optimality-guided model
  of differential adaptation to opposing perturbations*, J. Acoust.
  Soc. Am. 160, 1450–1464.
- Coordination model: Berthommier (2024), *Synthèse de syllabes avec un
  modèle de Maeda piloté par une représentation complexe*,
  JEP-TALN-RECITAL 2024, 541–548.
- Human anchors: Zeng, Niziolek & Parrell (2025), J. Exp. Psychol.:
  General 154(6); Rochet-Capellan & Ostry (2011), J. Neurosci. 31(8).
- Reference documents: the two documents in `../docs/`.
