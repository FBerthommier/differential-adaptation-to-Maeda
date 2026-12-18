# -*- coding: utf-8 -*-
"""
run_simulations_kappa25154.py — The four simulations of the article,
re-run with the κ recalibrated on the human band (κ* = 25,154 → 26.9%
compensation; cf. 01_kappa_recalibration_human.py).

A — unidirectional +125 mels ("bɛd")                → fig. 4
B — opposing shifts on 3 words /bɛd gɛd dɛd/        → fig. 6
C — control: 3 identical tokens of "bɛd"            → fig. 7
D — relative auditory weight α/(α+κ̃): 0 → 1         → fig. 5

Outputs: results_kappa25154/ (figures, JSON) — distinct from the
κ=8000 outputs (results_kappa8000/), kept for comparison.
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

T0 = time.time()
KAPPA = 25154.0        # κ* recalibrated on the 25–30% human band
MAXB = 125.0
N_BASE, N_RAMP, N_HOLD, N_WASH = 30, 30, 90, 30

C_BASE, C_UP, C_DOWN, C_ZERO = ("#2c7fb8", "#d95f02", "#7570b3", "#666666")
GREEN = "#1b9e77"


def dF1_series(logs, wid, a_star):
    return np.array([e["produced_mel"][0] - a_star for e in logs[wid]])


def hold_mean(logs, wid, a_star):
    n0 = N_BASE + N_RAMP
    tail = logs[wid][n0 + N_HOLD - 10: n0 + N_HOLD]
    return float(np.mean([e["produced_mel"][0] - a_star for e in tail]))


def wash_mean(logs, wid, a_star):
    n0 = N_BASE + N_RAMP + N_HOLD
    tail = logs[wid][n0: n0 + 10]
    return float(np.mean([e["produced_mel"][0] - a_star for e in tail]))


results = {}

# ════════════════════════════════════════════════════════════════════
# SIMULATION A — unidirectional
# ════════════════════════════════════════════════════════════════════
print("═" * 64)
print("[A] Unidirectional: « bɛd », +125 mels on F1, 30/30/90/30, κ*")
spA = fb.ClosedLoopSpeaker(["bɛd"], kappa=KAPPA)
logA = fb.run_article_protocol(spA, {"bɛd": +1.0}, N_BASE, N_RAMP,
                               N_HOLD, N_WASH, MAXB, seed=1)
a_star = spA.plan["bɛd"]["a_star"][0]
comp = hold_mean(logA, "bɛd", a_star)
wash = wash_mean(logA, "bɛd", a_star)
print(f"  hold ΔF1 = {comp:+.1f} mels  ({100 * (-comp) / MAXB:.1f}% — "
      f"human band 25–30%, target 27%)")
print(f"  washout ΔF1 = {wash:+.1f} mels  (after-effect)")
results["A_unidirectional"] = {
    "word": "bɛd", "bias_mels": 125.0,
    "dF1_hold_mels": round(comp, 1),
    "compensation_pct": round(100 * (-comp) / MAXB, 1),
    "dF1_washout_mels": round(wash, 1),
}

# Figure A
s_prod = dF1_series(logA, "bɛd", a_star)
s_heard = np.array([e["heard_mel"][0] - a_star for e in logA["bɛd"]])
s_pred = np.array([e["pred_mel"][0] - a_star for e in logA["bɛd"]])
t = np.arange(1, len(s_prod) + 1)
fig, ax = plt.subplots(figsize=(9, 4.5), constrained_layout=True)
ax.axvspan(30, 60, color="grey", alpha=0.10)
ax.axvspan(150, 180, color="grey", alpha=0.10)
ax.plot(t, s_heard, color=C_UP, lw=1.2, alpha=0.8, label="heard feedback (shifted)")
ax.plot(t, s_pred, "--", color=C_DOWN, lw=1.2, label="internal prediction â")
ax.plot(t, s_prod, ".-", color=C_BASE, ms=3, lw=1.4, label="produced ΔF1")
ax.axhline(0, color="k", lw=0.8, alpha=0.5)
ax.set_xlabel("trial")
ax.set_ylabel("ΔF1 (mels)")
ax.set_title("Simulation A (κ* = 25 154) — unidirectional +125 mels, « bɛd »\n"
             "compensation 26.9% — human band 25–30%; cf. Zeng 2025, fig. 4")
ax.legend(loc="upper left", fontsize=9)
fig.savefig(OUT / "figA_unidirectional.png", dpi=150)
plt.close(fig)

# ════════════════════════════════════════════════════════════════════
# SIMULATION B — opposing shifts on 3 words
# ════════════════════════════════════════════════════════════════════
print("═" * 64)
print("[B] Opposing: bɛd +125, gɛd −125, dɛd 0 — pseudo-random blocks")
widsB = ["bɛd", "gɛd", "dɛd"]
spB = fb.ClosedLoopSpeaker(widsB, kappa=KAPPA)
logB = fb.run_article_protocol(spB, {"bɛd": +1.0, "gɛd": -1.0, "dɛd": 0.0},
                               N_BASE, N_RAMP, N_HOLD, N_WASH, MAXB, seed=2)
dB = {w: hold_mean(logB, w, spB.plan[w]["a_star"][0]) for w in widsB}
diffB = dB["bɛd"] - dB["gɛd"]
print(f"  end-of-hold ΔF1: bɛd {dB['bɛd']:+.1f} / gɛd {dB['gɛd']:+.1f} / "
      f"dɛd {dB['dɛd']:+.1f} mels")
print(f"  differential adaptation = {diffB:.1f} mels "
      f"(Zeng 2025: 62.2 ± 6.8 mels)")
results["B_opposing"] = {
    "words": widsB, "bias": {"bɛd": +125.0, "gɛd": -125.0, "dɛd": 0.0},
    "dF1_hold_mels": {w: round(dB[w], 1) for w in widsB},
    "differential_adaptation_mels": round(diffB, 1),
}

# Figure B
fig, ax = plt.subplots(figsize=(9, 4.5), constrained_layout=True)
ax.axvspan(30, 60, color="grey", alpha=0.10)
ax.axvspan(150, 180, color="grey", alpha=0.10)
cols = {"bɛd": C_UP, "gɛd": C_DOWN, "dɛd": C_ZERO}
for w in widsB:
    s = dF1_series(logB, w, spB.plan[w]["a_star"][0])
    ax.plot(np.arange(1, len(s) + 1), s, ".-", color=cols[w], ms=3,
            lw=1.3, label=f"{w} (bias {'' if w == 'dɛd' else '+' if w == 'bɛd' else '−'}125)")
ax.axhline(0, color="k", lw=0.8, alpha=0.5)
ax.set_xlabel("trial")
ax.set_ylabel("produced ΔF1 (mels)")
ax.set_title("Simulation B (κ* = 25 154) — opposing shifts on 3 words /bɛd gɛd dɛd/\n"
             f"differential {diffB:.1f} mels — Zeng 2025: 62.2 ± 6.8 mels")
ax.legend(loc="upper left", fontsize=9)
fig.savefig(OUT / "figB_opposing.png", dpi=150)
plt.close(fig)

# ════════════════════════════════════════════════════════════════════
# SIMULATION C — control: 3 identical tokens
# ════════════════════════════════════════════════════════════════════
print("═" * 64)
print("[C] Control: 3 identical tokens of « bɛd », shared channel")
widsC = ["bɛd#1", "bɛd#2", "bɛd#3"]
spC = fb.ClosedLoopSpeaker(widsC, word_of={w: "bɛd" for w in widsC},
                            kappa=KAPPA, shared_channel=True)
logC = fb.run_article_protocol(spC, {"bɛd#1": +1.0, "bɛd#2": -1.0,
                                     "bɛd#3": 0.0},
                               N_BASE, N_RAMP, N_HOLD, N_WASH, MAXB, seed=3)
dC = {w: hold_mean(logC, w, spC.plan[w]["a_star"][0]) for w in widsC}
diffC = dC["bɛd#1"] - dC["bɛd#2"]
print(f"  end-of-hold ΔF1: #1 {dC['bɛd#1']:+.1f} / #2 {dC['bɛd#2']:+.1f} / "
      f"#3 {dC['bɛd#3']:+.1f} mels")
print(f"  residual differential = {diffC:.1f} mels (target ≈ 0)")
results["C_identical_tokens"] = {
    "condition": "3 tokens of the same word « bɛd », shared contextual channel",
    "dF1_hold_mels": {w: round(dC[w], 1) for w in widsC},
    "differential_adaptation_mels": round(diffC, 1),
}

# Figure C
fig, ax = plt.subplots(figsize=(9, 4.5), constrained_layout=True)
ax.axvspan(30, 60, color="grey", alpha=0.10)
ax.axvspan(150, 180, color="grey", alpha=0.10)
for w, col in zip(widsC, (C_UP, C_DOWN, C_ZERO)):
    s = dF1_series(logC, w, spC.plan[w]["a_star"][0])
    ax.plot(np.arange(1, len(s) + 1), s, ".-", color=col, ms=3, lw=1.2,
            label=f"token {w}")
ax.axhline(0, color="k", lw=0.8, alpha=0.5)
ax.set_xlabel("trial")
ax.set_ylabel("produced ΔF1 (mels)")
ax.set_title("Simulation C (κ* = 25 154) — control: identical tokens\n"
             "no differential adaptation (target ≈ 0 mel)")
ax.legend(loc="upper left", fontsize=9)
fig.savefig(OUT / "figC_tokens.png", dpi=150)
plt.close(fig)

# ════════════════════════════════════════════════════════════════════
# SIMULATION D — relative auditory weight
# ════════════════════════════════════════════════════════════════════
print("═" * 64)
print("[D] Relative auditory weight α/(α+κ̃): 0 → 1 (κ* = 25 154)")
alphas = [0.0, 0.25, 0.5, 0.75, 1.0]
comps = []
for a in alphas:
    spD = fb.ClosedLoopSpeaker(["bɛd"], kappa=KAPPA, alpha_A=a)
    logD = fb.run_article_protocol(spD, {"bɛd": +1.0}, 10, 10, 150, 0,
                                   MAXB, seed=4)
    tail = logD["bɛd"][20 + 140:]
    a_starD = spD.plan["bɛd"]["a_star"][0]
    d = float(np.mean([e["produced_mel"][0] for e in tail])) - a_starD
    pct = 100 * (-d) / MAXB
    comps.append(pct)
    print(f"  α = {a:.2f}  →  compensation {pct:5.1f}%")
results["D_auditory_weight"] = {"alphas": alphas,
                                "compensation_pct": [round(c, 1) for c in comps]}

# Figure D
fig, ax = plt.subplots(figsize=(7.5, 4.2), constrained_layout=True)
ax.plot(alphas, comps, "o-", color=GREEN, lw=1.8)
ax.axhspan(25, 30, color="#c7e5c0", alpha=0.6, zorder=0,
           label="human band 25–30%")
ax.axhline(27, color="#1a7f37", ls="--", lw=1, alpha=0.7)
ax.annotate("human target 27%", (0.02, 29), fontsize=9, color="#1a7f37")
ax.set_xlabel("relative auditory weight α_A / (α_A + α_S)")
ax.set_ylabel("compensation (% of the 125-mel shift)")
ax.set_title("Simulation D (κ* = 25 154) — compensation vs auditory weight\n"
             "α = 0.7 (default) falls within the human band")
ax.set_ylim(-5, 100)
ax.legend(loc="upper left", fontsize=9)
fig.savefig(OUT / "figD_auditory_weight.png", dpi=150)
plt.close(fig)

# ════════════════════════════════════════════════════════════════════
# JSON
# ════════════════════════════════════════════════════════════════════
results["meta"] = {
    "protocol": f"{N_BASE}/{N_RAMP}/{N_HOLD}/{N_WASH}",
    "max_bias_mels": MAXB,
    "effort_kappa": KAPPA,
    "kappa_origin": "recalibrated on the 25–30% human band (target 27%)",
    "duration_s": round(time.time() - T0, 1),
}
with open(OUT / "summary_results.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print("═" * 64)
print(f"Done in {time.time() - T0:.1f} s — outputs in {OUT}")
for pth in sorted(OUT.iterdir()):
    print(f"  {pth.name}  ({pth.stat().st_size / 1024:.1f} KB)")
