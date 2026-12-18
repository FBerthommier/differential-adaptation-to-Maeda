# Reproducibility — engine pinning for this campaign

The simulation scripts (`scripts/01_kappa_recalibration_human.py`,
`scripts/02a_simulations_kappa8000.py`,
`scripts/02b_simulations_kappa25154.py`,
`scripts/03_before_after_comparison.py`,
`scripts/04_reproducibility_verification.py`) consume the **live**
`timit-to-maeda` engine through `TIMIT_TO_MAEDA_HOME`
(`feedback.extract_plan` → `panphon_pipeline(...).Pval`).

**Validated engine state: commit `12ee821`** ("Merge
fix/coda-final-envelope: word-end reduced vowel reached softly") — the
state used for every number committed under `results_kappa25154/` and
`results_kappa8000/`.

## Why pinning matters — the without-hold merge

On 2026-12-18, the upstream `timit-to-maeda` `main` merged the
*without-hold* mode (`GEOMETRY_HOLDS = False` in
`synthSYL/trajectory.py`; commits `440b783`, `4db0975`, `1e51587`,
merged at `90d3cbf`). This removes the silent geometry-only word-end
holds and shortens every synthesized word. Measured impact on this
campaign's inputs (word `/bød/`, `T=16`):

| Quantity | `12ee821` (pinned) | merged `main` | Δ |
|---|---|---|---|
| stimulus Pval frames | 128 | 112 | −16 |
| `extract_plan("/bød/")` | — | — | **max abs Δ 0.745 Maeda units** |
| `extract_plan("/dEd/")` | — | — | **max abs Δ 0.593 Maeda units** |
| frame plant (`evaluate_frame` formants) | — | — | **0.0 Hz** (untouched) |

The articulatory plans `x0` consumed by `ClosedLoopSpeaker` therefore
change substantially on merged `main` (the relative extraction windows
— nucleus 35–65 %, onset/coda anchors — sample different frames once
the tail hold is gone). **Re-running scripts 01–04 on merged `main`
would produce different adaptation curves than the ones archived in
`results_kappa*/`.**

A runtime guard (`feedback.check_engine_commit()`) is now called at the
top of each simulation script: it prints a WARNING when the engine
checkout is not at the pinned commit, and fails when the commit cannot
be determined.

## How to run the campaign reproducibly

Pin the engine to the validated commit — either a dedicated clone or a
second worktree of your existing checkout:

```bash
# option A - dedicated clone
git clone https://github.com/FBERTHOMMIER/Timit-to-Maeda timit-campaign
git -C timit-campaign checkout 12ee821

# option B - worktree of the existing checkout (recommended)
git -C C:\path\to\timit-to-maeda worktree add ..\timit-campaign 12ee821

set TIMIT_TO_MAEDA_HOME=C:\path\to\timit-campaign
python scripts/02b_simulations_kappa25154.py
```

(`timit-old-main` next to this repository already satisfies the pin if
it is still detached at `12ee821` — verify with
`git -C ..\timit-old-main rev-parse --short HEAD`.)

## Adopting the without-hold engine instead

If you want the campaign re-run on the new engine timing, checkout
`main`, then re-execute scripts 01 → 02a → 02b → 03 → 04 **in that
order** (01 recalibrates κ* on the human band and 04 verifies the
stored deltas — both must be regenerated together with the
simulations), and archive the new `results_kappa*/` alongside the old
ones. Do not mix results produced by the two engine states in the same
comparison figure.
