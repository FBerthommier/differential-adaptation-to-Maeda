# -*- coding: utf-8 -*-
"""
kappa_recalibration_human.py — Recalibration of the closed-loop effort
cost κ on the 25–30% human band (instead of the ≈50% of the article's
figure 4).

Experimental justification ("Models vs experiment" report):
  - Mitsuya et al. 2011 / MacDonald et al. 2010 (JASA): proportional
    compensation 25–30% (Villacorta et al. 2007);
  - Zeng, Niziolek & Parrell 2025 (J. Neurosci., exp. 1, same protocol
    as ours): 18.2% (up) / 26.6% (down);
  - Hantzsch et al. 2022 (eLife): 33–40%.
  → retained target: 27% (low-center of the 25–30% band).

The calibration measures the compensation of the exact simulation A
("bɛd", +125 mels, 30/30/90/30, seed=1, α_A=0.7, clip 0.8) while
sweeping κ, then refines by secant iterations to converge on the target.
"""

from pathlib import Path as _P
ROOT = _P(__file__).resolve().parent.parent


import io
import json
import sys
import time
from pathlib import Path

# Windows consoles default to cp1252: force UTF-8 for the box-drawing output.
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace")

import numpy as np

sys.path.insert(0, str(ROOT / "engine"))
import feedback as fb

# Reproducibility guard: the archived results require the pinned
# engine commit (see REPRODUCIBILITY.md at the repository root).
fb.check_engine_commit()

OUT = ROOT / "results_kappa25154"
OUT.mkdir(parents=True, exist_ok=True)

TARGET = 27.0          # % compensation (human band 25–30%)
TOL = 1.0              # convergence tolerance (percentage points)
MAXB = 125.0
N_BASE, N_RAMP, N_HOLD, N_WASH = 30, 30, 90, 30


def compensation_for_kappa(kappa, seed=1):
    """Compensation (%) of the exact simulation A for a given κ."""
    sp = fb.ClosedLoopSpeaker(["b\u025bd"], kappa=kappa)
    logs = fb.run_article_protocol(sp, {"b\u025bd": +1.0}, N_BASE, N_RAMP,
                                   N_HOLD, N_WASH, MAXB, seed=seed)
    n0 = N_BASE + N_RAMP
    tail = logs["b\u025bd"][n0 + N_HOLD - 10: n0 + N_HOLD]
    a_star = sp.plan["b\u025bd"]["a_star"][0]
    d = float(np.mean([e["produced_mel"][0] for e in tail])) - a_star
    return 100 * (-d) / MAXB, d


T0 = time.time()
print(f"Target: {TARGET:.0f}% compensation (human band 25\u201330%)")
print("═" * 66)

# ── 1. Coarse sweep ──
sweep = []
for kappa in [8000, 12000, 16000, 20000, 24000, 32000]:
    pct, d = compensation_for_kappa(kappa)
    sweep.append({"kappa": kappa, "compensation_pct": round(pct, 2),
                  "dF1_mels": round(d, 1)})
    print(f"  κ = {kappa:6d}  →  compensation {pct:5.1f}%   "
          f"(ΔF1 {d:+.1f} mels)")

# ── 2. Initial interpolation in the sweep (piecewise linear) ──
kappas = np.array([s["kappa"] for s in sweep], dtype=float)
comps = np.array([s["compensation_pct"] for s in sweep], dtype=float)
kappa0 = float(np.interp(TARGET, comps[::-1], kappas[::-1]))  # increasing target
print("─" * 66)
print(f"  interpolation in the sweep  →  estimated κ {kappa0:,.0f}")

# ── 3. Secant refinement around the estimate ──
pct0, d0 = compensation_for_kappa(kappa0)
# pivot point: sweep point closest in compensation
kappa_p = float(kappas[np.argmin(np.abs(comps - TARGET))])
pct_p = float(comps[np.argmin(np.abs(comps - TARGET))])
kappa_c, pct_c, d_c = kappa0, pct0, d0
print(f"  κ = {kappa_c:8,.0f}  →  compensation {pct_c:5.1f}%")
best = (kappa_c, pct_c, d_c)
for it in range(5):
    if abs(pct_c - TARGET) <= TOL:
        break
    # secant through (κ_p, comp_p), (κ_c, comp_c)
    slope = (pct_c - pct_p) / (kappa_c - kappa_p) if kappa_c != kappa_p else 1e-6
    kappa_new = float(np.clip(kappa_c + (TARGET - pct_c) / slope, 9000, 200000))
    if abs(kappa_new - kappa_c) < 200:   # safeguard against stagnation
        kappa_new = kappa_c + (500 if TARGET > pct_c else -500)
    pct_new, d_new = compensation_for_kappa(kappa_new)
    kappa_p, pct_p = kappa_c, pct_c
    kappa_c, pct_c, d_c = kappa_new, pct_new, d_new
    print(f"  κ = {kappa_c:8,.0f}  →  compensation {pct_c:5.1f}%")
    if abs(pct_c - TARGET) < abs(best[1] - TARGET):
        best = (kappa_c, pct_c, d_new)

kappa_star, pct_star, d_star = best
print("═" * 66)
print(f"Retained κ* = {kappa_star:,.0f}  →  compensation {pct_star:.1f}% "
      f"(target {TARGET:.0f}%, ΔF1 {d_star:+.1f} mels)")

# ── 4. Calibration figure ──
import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
for f in ("/usr/share/fonts/truetype/chinese/NotoSansSC-Regular.ttf",
          "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
    try:
        fm.fontManager.addfont(f)
    except Exception:
        pass
import matplotlib.pyplot as plt
plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Noto Sans SC"]
plt.rcParams["axes.unicode_minus"] = False

fig, ax = plt.subplots(figsize=(8.5, 4.6), constrained_layout=True)
ax.axhspan(25, 30, color="#c7e5c0", alpha=0.6, zorder=0,
           label="human band 25\u201330%")
xs = [s["kappa"] for s in sweep]
ys = [s["compensation_pct"] for s in sweep]
ax.plot(xs, ys, "o-", color="#1b6ca8", lw=1.6,
        label="closed loop (exact simulation A)")
ax.axvline(kappa_star, color="#d95f02", ls="--", lw=1.6)
ax.plot([kappa_star], [pct_star], "*", ms=16, color="#d95f02",
        label=f"κ* = {kappa_star:,.0f} → {pct_star:.1f}%")
ax.axvline(8000, color="#888888", ls=":", lw=1.4)
ax.annotate("κ = 8000 (article cal.): 43.9%", (8000, 43.9), fontsize=9,
            color="#555555", xytext=(8300, 46),
            arrowprops=dict(arrowstyle="->", color="#888888", lw=0.9))
ax.set_xlabel("effort cost κ (mels²/unit²)")
ax.set_ylabel("compensation (% of the 125-mel shift)")
ax.set_xscale("log")
ax.set_ylim(0, 60)
ax.legend(loc="upper right", fontsize=9)
ax.set_title("Recalibration of κ on the 25\u201330% human band\n"
             "(target 27%; each point = full simulation A re-run)")
fig.savefig(OUT / "fig_kappa_calibration.png", dpi=150)
plt.close(fig)

# ── 5. JSON ──
with open(OUT / "kappa_calibration.json", "w", encoding="utf-8") as f:
    json.dump({
        "target_pct": TARGET,
        "human_band_pct": [25, 30],
        "kappa_before": 8000,
        "compensation_before_pct": 43.9,
        "kappa_retained": kappa_star,
        "compensation_pct": round(pct_star, 2),
        "dF1_mels": round(d_star, 1),
        "sweep": sweep,
        "refinement": [{"kappa": kappa0, "compensation_pct": round(pct0, 2)},
                       {"kappa": kappa_star, "compensation_pct": round(pct_star, 2)}],
        "duration_s": round(time.time() - T0, 1),
    }, f, ensure_ascii=False, indent=2)

print(f"\nDone in {time.time() - T0:.1f} s — outputs in {OUT}")
print(f"Next step: KAPPA = {kappa_star:,.0f} in 02b_simulations_kappa25154.py")
