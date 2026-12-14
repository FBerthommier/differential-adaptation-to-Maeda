# differential-adaptation-to-Maeda

Auditory closed-loop feedback on top of the timit-to-maeda articulatory
synthesizer — a reproducibility patch for the differential adaptation
paradigm of Elie, Šimko & Turk (JASA 160, 2026).

## Overlay — this repository is NOT standalone

This repository is an **overlay**: it does **not** contain `synthSYL/` or
`vlam.py`. It applies on top of an existing installation of
[`FBERTHOMMIER/timit-to-maeda`](https://github.com/FBERTHOMMIER/timit-to-maeda),
whose articulatory pipeline it uses directly. Prerequisites:

```bash
git clone https://github.com/FBERTHOMMIER/timit-to-maeda
export TIMIT_TO_MAEDA_HOME=/path/to/timit-to-maeda
python -c "import nltk; nltk.download('cmudict')"
```

(By default, a `timit-to-maeda` checkout next to this repository's root is
detected automatically; `TIMIT_TO_MAEDA_HOME` takes precedence.)

## Reproduced results

One single parameter changes — the effort cost κ = 8,000 → κ* = 25,154,
recalibrated on the human 25–30% compensation band — and the cascade on the
article's four simulations follows:

| Signature | Before (κ = 8,000) | After (κ* = 25,154) | Experimental reference |
|---|---|---|---|
| A — unidirectional compensation | 43.9% | **26.9%** | 25–30% band (Mitsuya 2011; Zeng 18.2/26.6%) |
| B — differential adaptation | 108.2 mels (6.8 σ) | **67.1 mels (0.73 σ)** | Zeng 2025: 62.17 ± 6.77 mels |
| C — identical tokens | 1.4 mels | **0.9 mels** | ≈ 0 mel |
| D — auditory weight range | 0 → 57.0% | **0 → 37.8%** | 0 → ≈ 30% |
| Data-deviation score | 158.9 | **27.8** (factor 5.7) | — |

The authentic values live in `reference/*.json`; the 8 key values are
re-played by `scripts/04_reproducibility_verification.py` (tolerances
±0.5 point of % on compensations, ±0.5 mel on ΔF1, ±1.5 mel on the
differential B).

## Repository layout

```
differential-adaptation-to-Maeda/
├── README.md                 ← this file
├── LICENSE                   ← MIT
├── requirements.txt          ← numpy/scipy/matplotlib/nltk (tested versions)
├── checksums.txt             ← MD5 of the engine, scripts, references, figures
├── .gitignore                ← keeps regenerable outputs out of git
├── engine/
│   └── feedback.py           ← ONLY addition to the upstream repo:
│                                ClosedLoopSpeaker + article protocol
│                                (upstream located via TIMIT_TO_MAEDA_HOME
│                                or a sibling clone)
├── scripts/
│   ├── run_all.sh                          ← full chain in one command (≈ 4 min)
│   ├── 01_kappa_recalibration_human.py     ← κ sweep + refinement → κ* (≈ 40 s)
│   ├── 02a_simulations_kappa8000.py        ← 4 simulations, κ = 8,000 (≈ 75 s)
│   ├── 02b_simulations_kappa25154.py       ← 4 simulations, κ* = 25,154 (≈ 75 s)
│   ├── 03_before_after_comparison.py       ← before/after score + ranking (< 5 s)
│   └── 04_reproducibility_verification.py  ← 8 values re-played against the
│                                             reference, tolerances ±0.5 mel
├── reference/                ← the values to reproduce (authentic JSON)
│   ├── kappa_calibration.json           ← κ* = 25,154 → 26.9%
│   ├── summary_kappa25154.json          ← A/B/C/D with κ*
│   ├── summary_kappa8000.json           ← A/B/C/D with κ = 8,000
│   └── before_after_comparison.json     ← score 158.9 → 27.8 + ranking
├── figures/                  ← the 7 final figures (PNG, 150 dpi)
└── docs/
    ├── Didactic_Article_closedloop.pdf   ← self-contained didactic article
    │                                       (main documentation entry point)
    ├── Didactic_Article_main.tex         ← LaTeX source of the article
    ├── figures/                          ← the article's figure set
    └── README.md                         ← how to recompile the PDF
```

## Reproduce

```bash
# 0. prerequisites: a timit-to-maeda installation (NOT included here)
git clone https://github.com/FBERTHOMMIER/timit-to-maeda
export TIMIT_TO_MAEDA_HOME=/path/to/timit-to-maeda
#    + cmudict corpus: python -c "import nltk; nltk.download('cmudict')"
#    + dependencies:  pip install -r requirements.txt

# 1. full chain (~4 minutes)
python scripts/01_kappa_recalibration_human.py      # ≈ 40 s → κ* = 25,154
python scripts/02a_simulations_kappa8000.py         # ≈ 75 s
python scripts/02b_simulations_kappa25154.py        # ≈ 75 s
python scripts/03_before_after_comparison.py        # < 5 s
python scripts/04_reproducibility_verification.py   # exit 0 expected
#    → "SUCCESS: the 8 reference values are reproduced within tolerances."

# 2. verification only (re-plays the 8 key simulations, ≈ 90 s)
python scripts/04_reproducibility_verification.py

# 3. integrity of the added engine (optional)
md5sum -c checksums.txt
#    or: bash scripts/run_all.sh  (steps 1–2 in one command)
```

Outputs are written to `results_kappa8000/` and `results_kappa25154/`
inside the repository root (figures, summary and comparison JSON) and are
git-ignored. Seeds are fixed per simulation (A: 1, B: 2, C: 3, D: 4);
protocol 30/30/90/30; shift ±125 mels.

Reference environment: Python 3.12, numpy 2.1.3, scipy 1.14.1,
matplotlib 3.9.2 (the VLAM engine relies on scipy interpolations and is
version-sensitive). If 04 fails: (1) check that `TIMIT_TO_MAEDA_HOME`
points at an up-to-date clone (this patch assumes `main` @ 3bf8ecc, v1.1.0);
(2) check versions — go back to numpy 2.1.x / scipy 1.14.x; (3) check
`md5sum -c checksums.txt`; (4) read 04's detailed output (expected vs
obtained vs tolerance).

## Scientific chain (summary)

The `ClosedLoopSpeaker` speaker model (`engine/feedback.py`, the only
addition to the upstream repository) produces words through the real
articulatory pipeline of the underlying timit-to-maeda installation
(synthSYL → Maeda/VLAM). On every trial the auditory feedback is perturbed
(±125 mels on F1, in the *heard* signal — the articulatory plant itself is
never biased), the error is converted into a motor correction (damped
Gauss–Newton) and braked by the effort cost κ. The original calibration
targeted the ≈50% of the article's figure 4; the recalibration targets the
direct human band 25–30% (Mitsuya/MacDonald, confirmed by Zeng
18.2/26.6%): κ* = 25,154 → compensation 26.9%. The cascade then follows
mechanically: differential 108.2 → 67.1 mels (0.73 σ from Zeng's human
measurement), extinction of identical tokens preserved, auditory weight
range recentered. Full detail in
`docs/Didactic_Article_closedloop.pdf`.

## Attribution

- Upstream repository: [`FBERTHOMMIER/timit-to-maeda`](https://github.com/FBERTHOMMIER/timit-to-maeda)
  — verified against revision `3bf8ecc` (`main`, v1.1.0); `synthSYL/` and
  `vlam.py` are NOT duplicated here, they are imported from that clone.
- Article modeled: Elie, Šimko & Turk, *An optimality-guided model of
  differential adaptation to opposing perturbations*,
  **JASA** 160(2), 1450–1464 (2026), DOI [10.1121/10.0044596](https://doi.org/10.1121/10.0044596).
- Experimental sources: Zeng, Niziolek & Parrell, *J. Neurosci.* 45 (2025),
  experiment 1; Mitsuya, Purcell & Munhall, *JASA* 130 (2011);
  MacDonald, Purcell & Munhall, *JASA* 128 (2010);
  Hantzsch et al., *eLife* 11 (2022).

## Revision

**Verified against timit-to-maeda @ 3bf8ecc** (`main`, v1.1.0) — the 8/8
reference values reproduce (exit 0 of
`scripts/04_reproducibility_verification.py`).

## License

MIT — see [LICENSE](LICENSE).
