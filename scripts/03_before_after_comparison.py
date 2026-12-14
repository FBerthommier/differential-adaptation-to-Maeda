# -*- coding: utf-8 -*-
"""
before_after_comparison.py — Fit score against the experimental data,
before (κ = 8000, article calibration) and after (κ* = 25,154, human
band 25–30% calibration) recalibration, against alternative models.

Experimental targets ("Models vs experiment" report):
  A = 29.1% (center of the cross-study range 18–40%)
  B = 62.17 ± 6.77 mels (Zeng 2025 exp. 1)
  C = 0 mel (theoretical target, article fig. 7)
  D = human range 0 → 30%
"""

from pathlib import Path as _P
ROOT = _P(__file__).resolve().parent.parent


import io
import json
import sys
from pathlib import Path

# Windows consoles default to cp1252: force UTF-8 for the box-drawing output.
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace")

import numpy as np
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

OUT = ROOT / "results_kappa25154"
A_CONSENSUS = 29.1
B_EXP, B_SD = 62.17, 6.77
D_HI = 30.0

# ── Before values: JSON of the κ = 8000 simulations ──
old = json.load(open(ROOT / "results_kappa8000" / "summary_results.json",
                     encoding="utf-8"))
# ── After values: JSON of the κ* = 25 154 simulations ──
new = json.load(open(OUT / "summary_results.json", encoding="utf-8"))

MODELS = {
    "Recalibrated closed loop\n(κ* = 25 154)": {
        "A_pct": abs(new["A_unidirectional"]["compensation_pct"]),
        "B_mels": abs(new["B_opposing"]["differential_adaptation_mels"]),
        "C_mels": abs(new["C_identical_tokens"]["differential_adaptation_mels"]),
        "D_pct": (0.0, new["D_auditory_weight"]["compensation_pct"][-1])},
    "Original closed loop\n(κ = 8 000, article cal.)": {
        "A_pct": abs(old["A_unidirectional"]["compensation_pct"]),
        "B_mels": abs(old["B_opposing"]["differential_adaptation_mels"]),
        "C_mels": abs(old["C_identical_tokens"]["differential_adaptation_mels"]),
        "D_pct": (0.0, old["D_auditory_weight"]["compensation_pct"][-1])},
    "Simplified model\n(affine predictor)": {
        "A_pct": 44.0, "B_mels": 107.9, "C_mels": 5.9, "D_pct": (0.0, 44.0)},
    "JASA 160 article\n(Optimality Predictor)": {
        "A_pct": 50.0, "B_mels": 100.0, "C_mels": 0.0, "D_pct": (0.0, 90.0)},
}


def err_pct(m, e):
    return abs(m - e) / abs(e) * 100 if e else abs(m)


rows = []
print("═" * 76)
print(f"{'model':<42} {'A %':>6} {'|eA|':>6} {'B mel':>7} {'σ B':>5} "
      f"{'C mel':>6} {'D hi%':>6} {'score':>7}")
for name, mv in MODELS.items():
    eA = err_pct(mv["A_pct"], A_CONSENSUS)
    eB = err_pct(mv["B_mels"], B_EXP)
    sigma_B = abs(mv["B_mels"] - B_EXP) / B_SD
    eC = abs(mv["C_mels"])
    eD = abs(mv["D_pct"][1] - D_HI) + max(0.0, D_HI - mv["D_pct"][1])
    total = eA + eB + eC * 5 + eD
    rows.append({"model": name, "A": mv["A_pct"], "B": mv["B_mels"],
                 "C": mv["C_mels"], "D": mv["D_pct"], "sigma_B": sigma_B,
                 "eA": eA, "eB": eB, "eC": eC, "eD": eD, "total": total})
    print(f"{name.replace(chr(10), ' '):<42} {mv['A_pct']:>6.1f} {eA:>6.1f} "
          f"{mv['B_mels']:>7.1f} {sigma_B:>5.2f} {mv['C_mels']:>6.1f} "
          f"{mv['D_pct'][1]:>6.1f} {total:>7.1f}")

best = min(rows, key=lambda x: x["total"])
old_row = [r for r in rows if "Original" in r["model"]][0]
new_row = [r for r in rows if "Recalibrated" in r["model"]][0]
print("─" * 76)
print(f"BEFORE (κ=8 000): score {old_row['total']:.1f}, B at {old_row['sigma_B']:.1f} σ")
print(f"AFTER (κ*=25 154): score {new_row['total']:.1f}, B at {new_row['sigma_B']:.2f} σ "
      f"— gain ×{old_row['total'] / new_row['total']:.1f}")
print(f"UPDATED VERDICT: {best['model'].replace(chr(10), ' ')}")

# ═══════════════ Figures ═══════════════
COLORS = {
    "Recalibrated closed loop\n(κ* = 25 154)": "#1b9e77",
    "Original closed loop\n(κ = 8 000, article cal.)": "#d95f02",
    "Simplified model\n(affine predictor)": "#e08214",
    "JASA 160 article\n(Optimality Predictor)": "#5e3c99",
}

# Fig 1 — before/after on the four signatures (grouped bars)
fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.3), constrained_layout=True)
names = ["κ = 8 000\n(before)", "κ* = 25 154\n(after)"]
pair = [old_row, new_row]
xs = np.arange(2)
ax = axes[0]
ax.axhspan(18, 40, color="#c7e5c0", alpha=0.5, zorder=0)
ax.bar(xs, [p["A"] for p in pair], width=0.5,
       color=[COLORS[p["model"]] for p in pair])
for x, p in zip(xs, pair):
    ax.text(x, p["A"] + 1.2, f"{p['A']:.1f} %", ha="center", fontsize=9)
ax.axhline(29.1, color="#1a7f37", ls="--", lw=1.4)
ax.text(0.98, 37.5, "consensus 29.1%", fontsize=8, color="#1a7f37", ha="right")
ax.set_xticks(xs, names)
ax.set_ylabel("compensation (%)")
ax.set_ylim(0, 60)
ax.set_title("A — unidirectional compensation\n(human band 18–40%)")
ax = axes[1]
ax.axhline(62.17, color="#1a7f37", ls="--", lw=1.4)
ax.axhspan(62.17 - 6.77, 62.17 + 6.77, color="#c7e5c0", alpha=0.5)
ax.bar(xs, [p["B"] for p in pair], width=0.5,
       color=[COLORS[p["model"]] for p in pair])
for x, p in zip(xs, pair):
    ax.text(x, p["B"] + 2, f"{p['B']:.1f} mels\n({p['sigma_B']:.2f} σ)", ha="center", fontsize=9)
ax.set_xticks(xs, names)
ax.set_ylabel("differential (mels)")
ax.set_ylim(0, 125)
ax.set_title("B — differential\n(Zeng 2025: 62.2 ± 6.8 mels)")
ax = axes[2]
ax.axhspan(0, 30, color="#c7e5c0", alpha=0.5, zorder=0)
for x, p in zip(xs, pair):
    ax.bar(x, p["D"][1], width=0.5, color=COLORS[p["model"]])
    ax.text(x, p["D"][1] + 1.5, f"0 → {p['D'][1]:.0f} %", ha="center", fontsize=9)
ax.set_xticks(xs, names)
ax.set_ylabel("upper bound of D (%)")
ax.set_ylim(0, 65)
ax.set_title("D — auditory-weight range\n(human band up to ≈30%)")
fig.suptitle("κ recalibration: cascading effect on signatures A, B, D", fontsize=12)
fig.savefig(OUT / "fig_before_after.png", dpi=150)
plt.close(fig)

# Fig 2 — updated score of the four models
fig, ax = plt.subplots(figsize=(9, 4.6), constrained_layout=True)
rs = sorted(rows, key=lambda x: x["total"])
names_r = [r["model"] for r in rs]
vals = [r["total"] for r in rs]
cols = [COLORS[n] for n in names_r]
bars = ax.barh(np.arange(len(rs)), vals, color=cols, height=0.55)
ax.set_yticks(np.arange(len(rs)), names_r)
ax.invert_yaxis()
for b, r in zip(bars, rs):
    ax.text(b.get_width() + 3, b.get_y() + b.get_height() / 2,
            f"{r['total']:.1f}", va="center", fontsize=10)
ax.set_xlabel("deviation score from experimental data (smaller = closer)")
ax.set_xlim(0, max(vals) * 1.15)
ax.set_title("Updated score: the recalibrated closed loop dominates the four models")
fig.savefig(OUT / "fig_updated_score.png", dpi=150)
plt.close(fig)

# ═══════════════ JSON ═══════════════
with open(OUT / "before_after_comparison.json", "w", encoding="utf-8") as f:
    json.dump({
        "experimental_targets": {"A_pct": A_CONSENSUS, "B_mels": B_EXP,
                                   "B_sd": B_SD, "C_mels": 0, "D_hi_pct": D_HI},
        "before": {"kappa": 8000, "A_pct": old_row["A"], "B_mels": old_row["B"],
                   "sigma_B": old_row["sigma_B"], "C_mels": old_row["C"],
                   "D_hi_pct": old_row["D"][1], "score": old_row["total"]},
        "after": {"kappa": 25154, "A_pct": new_row["A"], "B_mels": new_row["B"],
                  "sigma_B": new_row["sigma_B"], "C_mels": new_row["C"],
                  "D_hi_pct": new_row["D"][1], "score": new_row["total"]},
        "updated_ranking": [{"model": r["model"].replace("\n", " "),
                             "score": round(r["total"], 1)} for r in rs],
        "verdict": best["model"].replace("\n", " "),
    }, f, ensure_ascii=False, indent=2)

print("\nFigures + JSON written to", OUT)
for p in sorted(OUT.iterdir()):
    print("  ", p.name)
