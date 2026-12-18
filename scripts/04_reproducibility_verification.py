# -*- coding: utf-8 -*-
"""
04_reproducibility_check.py — Automated reproducibility check: re-runs
the key simulations and compares them to the reference values
(reference/*.json) within tolerances.

On failure: check dependency versions (requirements.txt, especially
numpy/scipy) and the engine MD5 (checksums.txt); the engine contains
numerical interpolations and filters that are version-sensitive.

Exit codes: 0 = all pass; 1 = at least one failure.
"""

import io
import json
import sys
from pathlib import Path

# Windows consoles default to cp1252: force UTF-8 for the box-drawing output.
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))

import numpy as np
import feedback as fb

# Reproducibility guard: the archived results require the pinned
# engine commit (see REPRODUCIBILITY.md at the repository root).
fb.check_engine_commit()

MAXB = 125.0
N_BASE, N_RAMP, N_HOLD, N_WASH = 30, 30, 90, 30

# Tolerances: the loop is deterministic (fixed seeds) but depends on
# scipy (interpolations); 0.5 mel / 0.5 percentage points covers
# cross-version micro-variants. Tolerance widened to 1.5 mels on the
# B differential (amplitude of 2 × 33 mels, i.e. a ×2 effect).
TOLS = {
    "A_comp_pct": 0.5,       # A compensation (%)
    "A_dF1_mels": 0.5,       # A hold ΔF1 (mels)
    "B_diff_mels": 1.5,      # B differential (mels)
    "B_bɛd_mels": 0.5,       # per-word compensation (mels)
    "C_diff_mels": 0.5,      # C residual differential (mels)
    "D_hi_pct": 0.5,         # D upper bound, α=1 (%)
}


def hold_mean(logs, wid, a_star):
    n0 = N_BASE + N_RAMP
    tail = logs[wid][n0 + N_HOLD - 10: n0 + N_HOLD]
    return float(np.mean([e["produced_mel"][0] for e in tail])) - a_star


def sim_A(kappa, seed=1):
    sp = fb.ClosedLoopSpeaker(["b\u025bd"], kappa=kappa)
    logs = fb.run_article_protocol(sp, {"b\u025bd": +1.0}, N_BASE, N_RAMP,
                                   N_HOLD, N_WASH, MAXB, seed=seed)
    return hold_mean(logs, "b\u025bd", sp.plan["b\u025bd"]["a_star"][0])


def sim_B(kappa, seed=2):
    wids = ["b\u025bd", "g\u025bd", "d\u025bd"]
    sp = fb.ClosedLoopSpeaker(wids, kappa=kappa)
    logs = fb.run_article_protocol(sp, {"b\u025bd": +1.0, "g\u025bd": -1.0,
                                        "d\u025bd": 0.0},
                                   N_BASE, N_RAMP, N_HOLD, N_WASH, MAXB,
                                   seed=seed)
    d = {w: hold_mean(logs, w, sp.plan[w]["a_star"][0]) for w in wids}
    return d["b\u025bd"] - d["g\u025bd"], d["b\u025bd"]


def sim_C(kappa, seed=3):
    wids = ["b\u025bd#1", "b\u025bd#2", "b\u025bd#3"]
    sp = fb.ClosedLoopSpeaker(wids, word_of={w: "b\u025bd" for w in wids},
                               kappa=kappa, shared_channel=True)
    logs = fb.run_article_protocol(sp, {"b\u025bd#1": +1.0, "b\u025bd#2": -1.0,
                                        "b\u025bd#3": 0.0},
                                   N_BASE, N_RAMP, N_HOLD, N_WASH, MAXB,
                                   seed=seed)
    d = {w: hold_mean(logs, w, sp.plan[w]["a_star"][0]) for w in wids}
    return d["b\u025bd#1"] - d["b\u025bd#2"]


def sim_D_hi(kappa, seed=4):
    sp = fb.ClosedLoopSpeaker(["b\u025bd"], kappa=kappa, alpha_A=1.0)
    logs = fb.run_article_protocol(sp, {"b\u025bd": +1.0}, 10, 10, 150, 0,
                                   MAXB, seed=seed)
    tail = logs["b\u025bd"][20 + 140:]
    a_star = sp.plan["b\u025bd"]["a_star"][0]
    d = float(np.mean([e["produced_mel"][0] for e in tail])) - a_star
    return 100 * (-d) / MAXB


# ═══════════ References ═══════════
ref = json.load(open(ROOT / "reference" / "summary_kappa25154.json",
                     encoding="utf-8"))
ref_old = json.load(open(ROOT / "reference" / "summary_kappa8000.json",
                        encoding="utf-8"))
kappa = ref["meta"]["effort_kappa"]

checks = [
    # (name, expected, tolerance, function to run)
    ("A_comp_pct (κ* = 25 154)", ref["A_unidirectional"]["compensation_pct"],
     TOLS["A_comp_pct"], lambda: abs(round(-sim_A(kappa) / MAXB * 100, 1))),
    ("A_dF1_mels (κ* = 25 154)", ref["A_unidirectional"]["dF1_hold_mels"],
     TOLS["A_dF1_mels"], lambda: round(sim_A(kappa), 1)),
    ("B_diff_mels (κ* = 25 154)", ref["B_opposing"]["differential_adaptation_mels"],
     TOLS["B_diff_mels"], lambda: abs(round(sim_B(kappa)[0], 1))),
    ("B_bɛd_mels (κ* = 25 154)", ref["B_opposing"]["dF1_hold_mels"]["b\u025bd"],
     TOLS["B_bɛd_mels"], lambda: round(sim_B(kappa)[1], 1)),
    ("C_diff_mels (κ* = 25 154)", ref["C_identical_tokens"]["differential_adaptation_mels"],
     TOLS["C_diff_mels"], lambda: abs(round(sim_C(kappa), 1))),
    ("D_hi_pct (κ* = 25 154)", ref["D_auditory_weight"]["compensation_pct"][-1],
     TOLS["D_hi_pct"], lambda: round(sim_D_hi(kappa), 1)),
    ("A_comp_pct (κ = 8 000)", ref_old["A_unidirectional"]["compensation_pct"],
     TOLS["A_comp_pct"], lambda: abs(round(-sim_A(8000.0) / MAXB * 100, 1))),
    ("B_diff_mels (κ = 8 000)", ref_old["B_opposing"]["differential_adaptation_mels"],
     TOLS["B_diff_mels"], lambda: abs(round(sim_B(8000.0)[0], 1))),
]

print("═" * 72)
print("REPRODUCIBILITY CHECK — timit-to-maeda closed loop")
print(f"κ* = {kappa:,.0f} (human-band recalibrated) + κ = 8 000 control")
print("═" * 72)
fails = 0
for name, expected, tol, fn in checks:
    got = fn()
    # the reference stores the differentials with their sign (B: negative,
    # "bɛd goes down more than gɛd goes up"); compare in absolute value.
    ok = abs(abs(got) - abs(expected)) <= tol
    status = "\u2713" if ok else "\u2717"
    print(f"  {status} {name:<28} expected {expected:>8}  got {got:>8}  "
          f"(tol ±{tol})")
    if not ok:
        fails += 1
print("─" * 72)
if fails:
    print(f"FAILURE: {fails} check(s) out of tolerance.")
    print("Check: dependency versions (pip freeze | grep -i 'numpy\\|scipy'),")
    print("engine MD5 (md5sum -c checksums.txt from the repository root).")
    sys.exit(1)
print("SUCCESS: the 8 reference values are reproduced within tolerances.")
print("The repository is reproducible on this environment.")
