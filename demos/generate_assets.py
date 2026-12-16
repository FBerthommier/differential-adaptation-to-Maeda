# -*- coding: utf-8 -*-
"""
generate_assets.py -- Precomputed data bundles + VLAM audio for the
standalone demo pages (demos/*.html).

Everything the browser animations play back is generated here, once,
by the real engine; the pages themselves never run the model. The
script is a passive consumer of the timit-to-maeda + feedback modules:
nothing in engine/, scripts/ or reference/ is modified.

Outputs (demos/assets/):
  data_experiment.js   simulations A-D at kappa* + calibration + score
  data_manifold.js     Berthommier manifold, vowel cycle, ellipses,
                       per-trial feedback path of simulation A (+B)
  data_tract.js        exact VLAM sagittal contours + formants along
                       the vowel cycle and the /bEd/ trajectories
  data_levels.js       7-DOF (parameter) vs 2-DOF (polar) loops:
                       simulation A at both levels + E4 transfer
  audio_*.wav          VLAM-synthesized clips, 20 kHz, -3 dBFS

Run:
  C:\\Users\\berthomf\\.zcode\\workspace\\venv314\\Scripts\\python.exe
  demos\\generate_assets.py
(The TIMIT_TO_MAEDA_HOME environment variable is set below, before
any engine import -- this file is the required wrapper.)

Runtime: about 4 minutes (a few thousand evaluate_frame calls at
~38 ms each). Seeds are fixed: every value is reproducible.
"""
from __future__ import annotations

import io
import json
import os
import sys
import time

# Windows consoles default to cp1252: force UTF-8 for IPA output.
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                       # patch root
ENGINE = os.path.join(ROOT, "engine")
TIMIT_HOME = r"C:\Users\berthomf\.zcode\workspace\timit-to-maeda"
REPO_K8000_JSON = (r"D:\Maeda-feedback\differential-adaptation-to-Maeda"
                   r"\results_kappa8000\summary_results.json")
CALIB_JSON = os.path.join(ROOT, "resultats_kappa25154", "calibrage_kappa.json")

# Wrapper requirement: the engine locates timit-to-maeda through this
# variable; it must be set BEFORE importing feedback.
os.environ["TIMIT_TO_MAEDA_HOME"] = TIMIT_HOME
sys.path.insert(0, ENGINE)

import numpy as np                                   # noqa: E402
from scipy.io.wavfile import write as wav_write      # noqa: E402

import feedback as fb                                # noqa: E402
from synthSYL.constants import CO                    # noqa: E402
from synthSYL.projection import compute_P            # noqa: E402
from vlam import (VlamState, SynthConfig,            # noqa: E402
                  evaluate_frame, synthwordfen)

ASSETS = os.path.join(HERE, "assets")
os.makedirs(ASSETS, exist_ok=True)

# ------------------------------------------------------------------
# Fixed operating point of the two reference articles
# ------------------------------------------------------------------
KAPPA = 25154.0          # kappa*  (parameter-level loop)
KAPPA_POL = 150000.0     # kappa*_pol (polar twin loop, article Sec. 3)
MAXB = 125.0             # mels
NB, NR, NH, NW = 30, 30, 90, 30                 # 30/30/90/30 protocol
ALPHAS_D = [0.0, 0.25, 0.5, 0.75, 1.0]

PARAM_NAMES = ["Jaw", "TongueBody", "TongueDorsum", "TongueTip",
               "LipProtrusion", "LipHeight", "LarynxHeight"]
PARAM_SHORT = ["Jaw", "Body", "Dorsum", "Tip", "LipP", "LipH", "Hy"]
PHASES = ["baseline", "ramp", "hold", "washout"]

# Berthommier coordination function: P - Omega = rho * Psi1 * cos(Psi2 - theta)
OMEGA = CO[:, 1].copy()
PSI1 = CO[:, 0].copy()
PSI2 = CO[:, 2].copy()
G = PSI1 * np.cos(PSI2)
H = PSI1 * np.sin(PSI2)

# Vowel cycle labels at the plant's own angles (synthSYL phonology).
VOWELS = [
    {"v": "i", "ipa": "i", "theta": 5 * np.pi / 3},
    {"v": "e", "ipa": "e", "theta": 3 * np.pi / 2},
    {"v": "E", "ipa": "\u025b", "theta": 4 * np.pi / 3},
    {"v": "a", "ipa": "a", "theta": np.pi},
    {"v": "O", "ipa": "\u0254", "theta": 2 * np.pi / 3},
    {"v": "o", "ipa": "o", "theta": np.pi / 2},
    {"v": "u", "ipa": "u", "theta": np.pi / 3},
]

_T0 = time.time()


def log(msg: str) -> None:
    print(f"[{time.time() - _T0:6.1f} s] {msg}", flush=True)


def r2(x):
    return round(float(x), 2)


def r3(x):
    return round(float(x), 3)


def write_js(fname: str, key: str, obj) -> None:
    path = os.path.join(ASSETS, fname)
    with open(path, "w", encoding="utf-8") as f:
        f.write("window.DATA = window.DATA || {};\n")
        f.write("window.DATA." + key + " = ")
        json.dump(obj, f, ensure_ascii=True, separators=(",", ":"))
        f.write(";\n")
    size = os.path.getsize(path)
    log(f"wrote {fname} ({size / 1024:.1f} KB)")
    if size > 2 * 1024 * 1024:
        raise RuntimeError(f"{fname} exceeds the 2 MB budget")


def phase_of(t: int) -> int:
    if t <= NB:
        return 0
    if t <= NB + NR:
        return 1
    if t <= NB + NR + NH:
        return 2
    return 3


def hold_tail(series):
    """Mean over the last 10 hold trials (measurement window)."""
    return float(np.mean(series[NB + NR + NH - 10: NB + NR + NH]))


def wash_tail(series):
    """Mean over the first 10 washout trials."""
    return float(np.mean(series[NB + NR + NH: NB + NR + NH + 10]))


# ======================================================================
# 0. Plant helpers
# ======================================================================
_CFG = SynthConfig()
_STATE = VlamState.initial(195)


def contour_of(P7):
    """Exact VLAM sagittal contour of a 7-parameter frame, in the
    display convention of vlam.plot_vocal_tract (x scaled by /29.5,
    re-anchored on point 55).  Returns (outer, inner) polylines:
    sagittal[29:58] is the outer wall, sagittal[0:29] the inner
    (tongue/larynx/lip) surface."""
    state, _spec, f1, f2, f3 = evaluate_frame(_STATE, np.asarray(P7, float),
                                              0.75, _CFG)
    sag = state.sagittal / 29.5
    mx, my = -0.0153, 138.4566
    x = sag[:, 0] - sag[55, 0] + mx
    y = sag[:, 1] + sag[55, 1] - my
    outer = [[r3(x[i]), r3(y[i])] for i in range(29, 58)]
    inner = [[r3(x[i]), r3(y[i])] for i in range(0, 29)]
    return outer, inner, [r2(f1), r2(f2), r2(f3)]


def synth_wav(path: str, Pval: np.ndarray, envelope: np.ndarray,
              tokens: list) -> dict:
    """VLAM synthesis -> 20 kHz 16-bit WAV normalized to -3 dBFS."""
    res = synthwordfen(state=_STATE, articulatory_params=Pval,
                       word_tokens=tokens, f0_scale=1.0, soft_rect_s=0.75,
                       envelope=envelope, config=_CFG)
    sig = np.asarray(res.signal, dtype=float)
    peak = float(np.max(np.abs(sig)))
    if peak < 1e-12:
        raise RuntimeError(f"null signal for {path}")
    sig = sig * (10.0 ** (-3.0 / 20.0)) / peak        # -3 dBFS
    wav_write(path, 20000, np.int16(np.clip(sig, -1, 1) * 32767))
    dur = len(sig) / 20000.0
    log(f"audio {os.path.basename(path)}: {dur:.2f} s, "
        f"{20 * np.log10(np.max(np.abs(sig))):.1f} dBFS")
    return {"file": os.path.basename(path), "duration_s": round(dur, 2),
            "frames": int(Pval.shape[0])}


# ======================================================================
# 1. Simulations A-D at kappa*  (parameter-level loop)
# ======================================================================
class Recorder:
    """Captures the internal state after every trial() call, without
    touching the engine: the recorded runs stay bit-identical.
    dkey selects the motor-state field name (delta / d)."""

    def __init__(self, speaker, dkey="delta"):
        self.speaker = speaker
        self.dkey = dkey
        self.rows = []
        self._orig = speaker.trial

        def patched(wid, bias):
            out = self._orig(wid, bias)
            p = self.speaker.plan[wid]
            self.rows.append({
                "wid": wid,
                "x": p["x_last"].copy(),
                "delta": p[dkey].copy(),
                "c": p["c"].copy(),
            })
            return out

        speaker.trial = patched

    def by_wid(self, wid):
        return [r for r in self.rows if r["wid"] == wid]


log("Simulation A (kappa* = 25154, bEd, +125 mels, seed 1)")
spA = fb.ClosedLoopSpeaker(["b\u025bd"], kappa=KAPPA)
recA = Recorder(spA)
logA = fb.run_article_protocol(spA, {"b\u025bd": +1.0}, NB, NR, NH, NW,
                               MAXB, seed=1)
a_star_A = spA.plan["b\u025bd"]["a_star"]
rowsA = recA.by_wid("b\u025bd")

dA_prod = np.array([e["produced_mel"][0] - a_star_A[0] for e in logA["b\u025bd"]])
dA_heard = np.array([e["heard_mel"][0] - a_star_A[0] for e in logA["b\u025bd"]])
dA_pred = np.array([e["pred_mel"][0] - a_star_A[0] for e in logA["b\u025bd"]])
dA_bias = np.array([e["heard_mel"][0] - e["produced_mel"][0] for e in logA["b\u025bd"]])
dA_cnorm = np.array([float(np.linalg.norm(r["c"])) for r in rowsA])
dA_dnorm = np.array([float(np.linalg.norm(r["delta"])) for r in rowsA])

holdA = hold_tail(dA_prod)
washA = wash_tail(dA_prod)
compA = 100.0 * (-holdA) / MAXB
heardA = hold_tail(dA_heard)
log(f"  A hold dF1 = {holdA:+.1f} mels ({compA:.1f}% | article: -33.6 mels,"
    f" 26.9%) | washout {washA:+.1f} (article: -34.7) | heard {heardA:+.1f}")

simA = {
    "word": "b\u025bd",
    "kappa": KAPPA,
    "seed": 1,
    "aStarHz": [r2(v) for v in fb.formants_of(spA.plan["b\u025bd"]["x0"])],
    "aStarMelF1": r2(a_star_A[0]),
    "trials": {
        "t": list(range(1, NB + NR + NH + NW + 1)),
        "prod": [r2(v) for v in dA_prod],
        "heard": [r2(v) for v in dA_heard],
        "pred": [r2(v) for v in dA_pred],
        "bias": [r2(v) for v in dA_bias],
        "deltaNorm": [r3(v) for v in dA_dnorm],
        "cNorm": [r3(v) for v in dA_cnorm],
        "x": [[r3(v) for v in r["x"]] for r in rowsA],
        "delta": [[r3(v) for v in r["delta"]] for r in rowsA],
    },
    "stats": {
        "dF1Hold": r2(holdA), "compPct": r2(compA), "dF1Wash": r2(washA),
        "heardHold": r2(heardA), "dF1RampEnd": r2(dA_prod[NB + NR - 1]),
        "deltaHoldNorm": r3(float(np.linalg.norm(rowsA[NB + NR + NH - 1]["delta"]))),
    },
}

# ---- Simulation B -----------------------------------------------------
log("Simulation B (opposing shifts on bEd gEd dEd, seed 2)")
widsB = ["b\u025bd", "g\u025bd", "d\u025bd"]
spB = fb.ClosedLoopSpeaker(widsB, kappa=KAPPA)
recB = Recorder(spB)
logB = fb.run_article_protocol(spB, {"b\u025bd": +1.0, "g\u025bd": -1.0,
                                     "d\u025bd": 0.0},
                               NB, NR, NH, NW, MAXB, seed=2)
simB_words = {}
holdB_raw = {}
for w in widsB:
    s = np.array([e["produced_mel"][0] - spB.plan[w]["a_star"][0]
                  for e in logB[w]])
    h = hold_tail(s)
    holdB_raw[w] = h
    simB_words[w] = {
        "bias": {"b\u025bd": +125.0, "g\u025bd": -125.0, "d\u025bd": 0.0}[w],
        "aStarMelF1": r2(spB.plan[w]["a_star"][0]),
        "prod": [r2(v) for v in s],
        "dF1Hold": r2(h),
        "deltaHold": [r3(v) for v in np.mean(
            [r["delta"] for r in recB.by_wid(w)[NB + NR + NH - 10: NB + NR + NH]],
            axis=0)],
    }
    log(f"  B {w}: hold {h:+.1f} mels")
diffB = holdB_raw["b\u025bd"] - holdB_raw["g\u025bd"]
log(f"  B differential = {diffB:.1f} mels (article: 67.1 | Zeng 2025:"
    f" 62.17 +/- 6.77)")

# ---- Simulation C -----------------------------------------------------
log("Simulation C (3 identical tokens of bEd, shared channel, seed 3)")
widsC = ["b\u025bd#1", "b\u025bd#2", "b\u025bd#3"]
spC = fb.ClosedLoopSpeaker(widsC, word_of={w: "b\u025bd" for w in widsC},
                           kappa=KAPPA, shared_channel=True)
logC = fb.run_article_protocol(spC, {"b\u025bd#1": +1.0, "b\u025bd#2": -1.0,
                                     "b\u025bd#3": 0.0},
                               NB, NR, NH, NW, MAXB, seed=3)
simC_words = {}
for w in widsC:
    s = np.array([e["produced_mel"][0] - spC.plan[w]["a_star"][0]
                  for e in logC[w]])
    h = hold_tail(s)
    simC_words[w] = {"prod": [r2(v) for v in s], "dF1Hold": r2(h)}
    log(f"  C {w}: hold {h:+.1f} mels")
diffC = simC_words["b\u025bd#1"]["dF1Hold"] - simC_words["b\u025bd#2"]["dF1Hold"]
log(f"  C residual differential = {diffC:.1f} mels (article: 0.9)")

# ---- Simulation D -----------------------------------------------------
log("Simulation D (auditory weight sweep, protocol 10/10/150/0, seed 4)")
compD = []
for a in ALPHAS_D:
    spD = fb.ClosedLoopSpeaker(["b\u025bd"], kappa=KAPPA, alpha_A=a)
    logD = fb.run_article_protocol(spD, {"b\u025bd": +1.0}, 10, 10, 150, 0,
                                   MAXB, seed=4)
    tail = logD["b\u025bd"][20 + 140:]
    d = float(np.mean([e["produced_mel"][0] for e in tail])) \
        - spD.plan["b\u025bd"]["a_star"][0]
    compD.append(100.0 * (-d) / MAXB)
    log(f"  D alpha={a:.2f} -> {compD[-1]:.1f}%")

# ======================================================================
# 2. Calibration + gap score (engine outputs + script-03 formula)
# ======================================================================
log("Calibration sweep + gap score")
calib = {"sweep": [], "kappaRetained": KAPPA, "compPctRetained": r2(compA)}
if os.path.isfile(CALIB_JSON):
    with open(CALIB_JSON, encoding="utf-8") as f:
        eng = json.load(f)
    calib["sweep"] = [{"kappa": p["kappa"], "compPct": p["compensation_pct"],
                       "dF1Mels": p["dF1_mels"]} for p in eng["sweep"]]
    # the patch's own output uses the French key "kappa_retenu"
    calib["kappaRetained"] = round(eng.get("kappa_retenu",
                                           eng.get("kappa_retained", KAPPA)))
else:
    log("  WARNING: calibrage_kappa.json not found -- empty sweep")
before = {"A": 43.9, "B": 108.2, "C": 1.4, "D": 57.0}
if os.path.isfile(REPO_K8000_JSON):
    with open(REPO_K8000_JSON, encoding="utf-8") as f:
        old = json.load(f)
    before = {
        "A": abs(old["A_unidirectional"]["compensation_pct"]),
        "B": abs(old["B_opposing"]["differential_adaptation_mels"]),
        "C": abs(old["C_identical_tokens"]["differential_adaptation_mels"]),
        "D": abs(old["D_auditory_weight"]["compensation_pct"][-1]),
    }
else:
    log("  WARNING: kappa-8000 JSON not found -- article values used")

A_CONSENSUS, B_EXP, B_SD, D_HI = 29.1, 62.17, 6.77, 30.0


def gap_score(A, B, C, D):
    eA = abs(A - A_CONSENSUS) / A_CONSENSUS * 100.0
    eB = abs(B - B_EXP) / B_EXP * 100.0
    eC = abs(C) * 5.0
    eD = abs(D - D_HI) + max(0.0, D_HI - D)
    return round(eA + eB + eC + eD, 1)


score = {
    "human": {"A": 27.0, "A_band": [25, 30], "B": B_EXP, "B_sd": B_SD,
              "C": 0.0, "D_hi": 30.0},
    "before": {**{k: r2(v) for k, v in before.items()},
               "score": gap_score(before["A"], before["B"], before["C"],
                                  before["D"]),
               "kappa": 8000},
    "after": {"A": r2(compA), "B": r2(abs(diffB)), "C": r2(abs(diffC)),
              "D": r2(compD[-1]), "score": gap_score(abs(compA), abs(diffB),
                                                     abs(diffC), compD[-1]),
              "kappa": int(KAPPA)},
    "referenceTheory": {"A": 50.0, "B": 100.0, "C": 0.0, "D": 90.0,
                        "score": gap_score(50.0, 100.0, 0.0, 90.0)},
}
log(f"  gap score before {score['before']['score']} -> after "
    f"{score['after']['score']} (article: 158.9 -> 27.8); "
    f"reference theory {score['referenceTheory']['score']} (article: 192.7)")

data_experiment = {
    "meta": {
        "protocol": f"{NB}/{NR}/{NH}/{NW}",
        "maxBiasMels": MAXB,
        "phases": PHASES,
        "phaseBounds": [NB, NB + NR, NB + NR + NH, NB + NR + NH + NW],
        "kappa": KAPPA,
        "params": PARAM_NAMES,
        "paramsShort": PARAM_SHORT,
        "human": {"zengDifferential": [62.17, 6.77],
                  "zengWords": {"up": [-22.79, 2.34], "down": [33.23, 2.63],
                                "zero": [5.06, 2.45]},
                  "compBand": [25, 30], "compTarget": 27},
    },
    "simA": simA,
    "simB": {"words": simB_words, "differential": r2(diffB)},
    "simC": {"condition": "3 tokens of the same word b\u025bd, shared "
             "contextual channel", "words": simC_words,
             "differential": r2(diffC)},
    "simD": {"alphas": ALPHAS_D, "compPct": [r2(c) for c in compD]},
    "calibration": calib,
    "score": score,
}
write_js("data_experiment.js", "experiment", data_experiment)

# ======================================================================
# 3. Manifold data (coordination function, cycle, ellipses, path)
# ======================================================================
log("Manifold: projection of the simulation-A path")


def project_manifold(x):
    """Least-squares projection of a Maeda vector onto the affine disk
    Omega + u*G + v*H, (u, v) clipped to the unit disk (article, Sec. 4).
    distance = ||x - P_disk||: the part of x outside the manifold."""
    r = np.asarray(x, float) - OMEGA
    M = np.column_stack([G, H])
    uv, *_ = np.linalg.lstsq(M, r, rcond=None)
    n = float(np.linalg.norm(uv))
    rho = min(n, 1.0)
    if n > 1.0:
        uc, vc = uv[0] / n, uv[1] / n          # clip to the disk boundary
    else:
        uc, vc = uv[0], uv[1]
    p_disk = OMEGA + uc * G + vc * H
    dist = float(np.linalg.norm(np.asarray(x, float) - p_disk))
    theta = float(np.mod(np.arctan2(uv[1], uv[0]), 2 * np.pi))
    return rho, theta, dist, uv


def tangential_share(delta, uv):
    """Tangential fraction of the in-disk component of a correction,
    decomposed at the operating point (u, v) along the radial direction."""
    M = np.column_stack([G, H])
    d_uv, *_ = np.linalg.lstsq(M, np.asarray(delta, float), rcond=None)
    n = float(np.linalg.norm(d_uv))
    nu = float(np.linalg.norm(uv))
    if n < 1e-9 or nu < 1e-9:
        return 0.0, 0.0, 0.0
    e_rad = uv / nu                            # unit radial direction
    radial = (float(np.dot(d_uv, e_rad))) * e_rad
    tang = d_uv - radial
    return float(np.linalg.norm(tang) / n), d_uv[0], d_uv[1]


# vowel cycle: rho = 1 cardinal samples + the seven vowel markers
cardinals = []
for k in range(6):
    th = k * np.pi / 3
    cardinals.append({"theta": r3(th), "P": [r3(v) for v in compute_P(1.0, th)]})
vowel_marks = [{"v": v["v"], "theta": r3(v["theta"]),
                "P": [r3(p) for p in compute_P(1.0, v["theta"])]}
               for v in VOWELS]

# the two group ellipses, 120 samples of the rho = 1 cycle
ELL_N = 120
vis_ellipse, tong_ellipse = [], []
for k in range(ELL_N):
    th = 2 * np.pi * k / ELL_N
    P = compute_P(1.0, th)
    vis_ellipse.append([r3(P[0]), r3(P[5]), r3(P[4])])       # Jaw, LipH, LipP
    tong_ellipse.append([r3(P[1]), r3(P[3]), r3(P[2])])      # Body, Tip, Dorsum

# per-trial path of simulation A (and B reversal at end of hold)
pathA = []
for i, r in enumerate(rowsA):
    rho, theta, dist, uv = project_manifold(r["x"])
    tsh, du, dv = tangential_share(r["delta"], uv)
    pathA.append({
        "t": i + 1, "rho": r3(rho), "theta": r3(theta), "dist": r3(dist),
        "deltaNorm": r3(float(np.linalg.norm(r["delta"]))),
        "tangShare": r3(tsh),
        "x": [r3(v) for v in r["x"]],
        "deltaPct": [r3(100.0 * r["delta"][j] / abs(PSI1[j])) for j in range(7)],
    })

# summary rows follow the engine's measurement windows: means over the
# last 10 hold trials (hold row), first 10 washout trials (washout row)
win_base = rowsA[:NB]
win_hold = rowsA[NB + NR + NH - 10: NB + NR + NH]
win_wash = rowsA[NB + NR + NH: NB + NR + NH + 10]


def win_proj(win):
    pr = [project_manifold(r["x"]) for r in win]
    dist = float(np.mean([p[2] for p in pr]))
    rho = float(np.mean([p[0] for p in pr]))
    theta = float(np.mean([p[1] for p in pr]))
    return dist, rho, theta


dist_b, rho_b, th_b = win_proj(win_base)
dist_h, rho_h, th_h = win_proj(win_hold)
dist_w, rho_w, th_w = win_proj(win_wash)
delta_hold = np.mean([r["delta"] for r in win_hold], axis=0)
delta_holdB = np.mean(
    [r["delta"] for r in recB.by_wid("g\u025bd")[NB + NR + NH - 10: NB + NR + NH]],
    axis=0)
uv_hold = project_manifold(rowsA[NB + NR + NH - 1]["x"])[3]
tsh_h, _, _ = tangential_share(delta_hold, uv_hold)

man_stats = {
    "table": {
        "baseline": {"dist": r3(dist_b), "rho": r3(rho_b), "theta": r3(th_b),
                     "deltaNorm": 0.0},
        "endHold": {"dist": r3(dist_h), "rho": r3(rho_h), "theta": r3(th_h),
                    "deltaNorm": r3(float(np.mean(
                        [np.linalg.norm(r["delta"]) for r in win_hold])))},
        "washout": {"dist": r3(dist_w), "rho": r3(rho_w), "theta": r3(th_w),
                    "deltaNorm": r3(float(np.mean(
                        [np.linalg.norm(r["delta"]) for r in win_wash])))},
    },
    "plan": {**{k: r3(v) for k, v in
                zip(("dist", "rho", "theta"),
                    (project_manifold(spA.plan["b\u025bd"]["x0"])[i]
                     for i in (2, 0, 1)))},
             "note": "the off-disk offset of the CVC plan is the "
                     "consonantal gesture"},
    "dTheta": r3(th_h - th_b),
    "tangShareHold": r3(tsh_h),
    "perParamDeltaHold": [r3(v) for v in delta_hold],
    "perParamPctHold": [r3(100.0 * delta_hold[j] / abs(PSI1[j])) for j in range(7)],
    "perParamDeltaHoldB": [r3(v) for v in delta_holdB],
    "perParamPctHoldB": [r3(100.0 * delta_holdB[j] / abs(PSI1[j]))
                         for j in range(7)],
    "psi1": [r3(v) for v in PSI1],
}
log(f"  A table: dist {dist_b:.3f}->{dist_h:.3f}->{dist_w:.3f} "
    f"(article: 0.355->0.392->0.376) | rho {rho_b:.3f}->{rho_h:.3f} "
    f"(article: 0.78->0.79) | theta {th_b:.3f}->{th_h:.3f} "
    f"(article: 4.29->4.35)")
log(f"  tangential share {tsh_h * 100:.0f}% (article: 70%), dTheta "
    f"{th_h - th_b:+.3f} rad (article: +0.05)")
log(f"  per-param at hold (Maeda units): "
    f"{[round(float(v), 2) for v in delta_hold]} "
    f"(article: 0.10 -0.12 -0.04 0.08 0.01 0.01 -0.03)")
log(f"  per-param % of Psi1: {[round(v, 1) for v in man_stats['perParamPctHold']]} "
    f"(article max: 6.5% on Jaw)")
log(f"  plan: dist {man_stats['plan']['dist']:.3f} (article: 0.30), "
    f"rho {man_stats['plan']['rho']:.3f}, theta {man_stats['plan']['theta']:.3f}")

data_manifold = {
    "meta": {
        "omega": [r3(v) for v in OMEGA],
        "psi1": [r3(v) for v in PSI1],
        "psi2": [r3(v) for v in PSI2],
        "G": [r3(v) for v in G],
        "H": [r3(v) for v in H],
        "paramsShort": PARAM_SHORT,
        "cycleFormula": "P_i - Omega_i = rho * Psi1_i * cos(Psi2_i - theta)",
    },
    "cycle": {"cardinals": cardinals, "vowels": vowel_marks},
    "ellipses": {
        "visible": {"axes": ["Jaw", "LipH", "LipP"], "pts": vis_ellipse},
        "tongue": {"axes": ["Body", "Tip", "Dorsum"], "pts": tong_ellipse},
        "hyoidRange": [-2.0, 2.0],
    },
    "pathA": pathA,
    "stats": man_stats,
}
write_js("data_manifold.js", "manifold", data_manifold)

# ======================================================================
# 4. Tract geometry (exact VLAM sagittal contours)
# ======================================================================
log("Tract: VLAM contours along the cycle and the bEd trajectories")
statics = []

neutral = OMEGA.copy()
o, i_, f = contour_of(neutral)
statics.append({"id": "neutral", "label": "Neutral Omega",
                "params": [r3(v) for v in neutral], "formantsHz": f,
                "outer": o, "inner": i_})

for v in VOWELS:
    P = compute_P(1.0, v["theta"])
    o, i_, f = contour_of(P)
    statics.append({"id": f"v_{v['v']}", "label": f"/{v['ipa']}/",
                    "params": [r3(p) for p in P], "formantsHz": f,
                    "outer": o, "inner": i_})


def trajectory_frames(Pval, stride=4):
    frames = []
    for k in range(0, Pval.shape[0], stride):
        o, i_, f = contour_of(Pval[k])
        frames.append({"params": [r3(v) for v in Pval[k]],
                       "formantsHz": f, "outer": o, "inner": i_})
    return frames


res_bed = fb.run_pipeline("b\u025bd")
# End-of-hold production: plan trajectory + the constant motor correction
# (mean over the last 10 hold trials, the measurement window). The loop
# corrects the vowel target; the consonantal context is left untouched
# (article Sec. 4).
Pval_hold = res_bed.Pval + delta_hold[None, :]

traj_base = trajectory_frames(res_bed.Pval)
traj_hold = trajectory_frames(Pval_hold)
log(f"  bEd trajectory: {res_bed.Pval.shape[0]} frames -> "
    f"{len(traj_base)} samples; hold correction "
    f"{[round(float(v), 2) for v in delta_hold]}")

data_tract = {
    "meta": {"note": "Exact VLAM sagittal contours (58 points) in the "
             "display convention of vlam.plot_vocal_tract; outer = "
             "sagittal[29:58], inner = sagittal[0:29]; formants in Hz.",
             "params": PARAM_NAMES},
    "statics": statics,
    "bedBaseline": {"stride": 4, "frames": traj_base},
    "bedHold": {"stride": 4, "frames": traj_hold},
}
write_js("data_tract.js", "tract", data_tract)

# ======================================================================
# 5. Audio (VLAM re-synthesis; the heard feedback is re-synthesized
#    with the articulatory adjustment, never post-processed)
# ======================================================================
log("Audio: VLAM synthesis of the demo clips")
audio_index = []

# (i) baseline production of /bEd/
p = os.path.join(ASSETS, "audio_bed_baseline.wav")
info = synth_wav(p, res_bed.Pval, res_bed.envelope, res_bed.tokens)
audio_index.append({**info, "id": "bed_baseline",
                    "what": "/bEd/ baseline plan (no correction)"})

# (ii) heard feedback during hold: the shift is produced by RE-SYNTHESIS
# with the least-norm articulatory step that raises F1 by +125 mels
# through the word's own Jacobian: dx = Jt (J Jt)^-1 b.  This is the
# articulatory stand-in for what the speaker's ear receives; the
# parameter-to-shift mapping is documented in the README.
J = spA.plan["b\u025bd"]["J"]
b = np.array([MAXB, 0.0, 0.0])
dx_heard = J.T @ np.linalg.solve(J @ J.T, b)
log(f"  heard-feedback articulatory step (Maeda units): "
    f"{[round(float(v), 3) for v in dx_heard]} (least-norm, all 7)")
f_before = fb.formants_of(res_bed.Pval[int(res_bed.Pval.shape[0] * 0.5)])
f_after = fb.formants_of(res_bed.Pval[int(res_bed.Pval.shape[0] * 0.5)] + dx_heard)
log(f"  nucleus F1 {f_before[0]:.0f} Hz -> {f_after[0]:.0f} Hz "
    f"({fb.hz2mel(f_after[0]) - fb.hz2mel(f_before[0]):+.0f} mels)")
p = os.path.join(ASSETS, "audio_bed_heard.wav")
info = synth_wav(p, res_bed.Pval + dx_heard[None, :], res_bed.envelope,
                 res_bed.tokens)
audio_index.append({**info, "id": "bed_heard",
                    "what": "/bEd/ heard during hold: re-synthesized with "
                            "the least-norm Jacobian step raising F1 by "
                            "+125 mels (mainly Jaw, Body)"})

# (iii) corrected production at the end of hold
p = os.path.join(ASSETS, "audio_bed_hold.wav")
info = synth_wav(p, Pval_hold, res_bed.envelope, res_bed.tokens)
audio_index.append({**info, "id": "bed_hold",
                    "what": "/bEd/ production at the end of hold (plan + "
                            "measured motor correction)"})

# (iv) phrase "ba di gu" at the four protocol phases: the plan trajectory
# plus the motor correction measured at the end of each phase.
res_phrase = fb.run_pipeline("ba di gu")
phase_trial = {"baseline": 1, "ramp": NB + NR, "hold": NB + NR + NH,
               "washout": NB + NR + NH + NW}
for ph, t in phase_trial.items():
    dph = rowsA[t - 1]["delta"]
    p = os.path.join(ASSETS, f"audio_badigu_{ph}.wav")
    info = synth_wav(p, res_phrase.Pval + dph[None, :], res_phrase.envelope,
                     res_phrase.tokens)
    audio_index.append({**info, "id": f"badigu_{ph}",
                        "what": f"'ba di gu' with the {ph}-phase correction "
                                f"(trial {t})"})

write_js("data_audio.js", "audio", {"clips": audio_index})

# ======================================================================
# 6. Levels study: parameter loop (7 DOF) vs polar twin loop (2 DOF)
# ======================================================================
log("Polar twin loop (article Sec. 3) -- consumer-side reconstruction")


class PolarLoopSpeaker:
    """Twin speaker whose motor correction acts on the vowel nucleus's
    POLAR target (rho, theta), pre-projection (article Sec. 3).
    Reconstruction follows the article's description point by point:
    operating point by bounded least-squares inversion of the plant's
    own projection compute_P (rho in [0.05, 1.2]), (3x2) Jacobian of
    plant(compute_P) by finite differences, the same damped Gauss-Newton
    step re-solved in 2D, identical channel/LMS/protocol/seeds."""

    RHO_BOUNDS = (0.05, 1.2)

    def __init__(self, wids, word_of=None, kappa=KAPPA_POL, r_c=0.02,
                 eta=0.05, clip_delta=0.8, alpha_A=0.7,
                 shared_channel=False):
        self.wids = list(wids)
        self.kappa = kappa
        self.r_c = r_c
        self.eta = eta
        self.clip_delta = clip_delta
        self.alpha_A = alpha_A
        self.plan = {}
        M = np.column_stack([G, H])
        for wid in self.wids:
            base = (word_of or {}).get(wid, wid)
            x0 = fb.extract_plan(base)
            uv, *_ = np.linalg.lstsq(M, x0 - OMEGA, rcond=None)
            rho0 = float(np.clip(np.linalg.norm(uv), *self.RHO_BOUNDS))
            theta0 = float(np.mod(np.arctan2(uv[1], uv[0]), 2 * np.pi))
            # the loop lives at the operating point: its auditory target
            # is the acoustics of the re-projected frame, so a bias-free
            # word produces exactly a_star (no channel drift)
            a_star = fb.plant_mel(compute_P(rho0, theta0))
            h = 0.01
            a0 = fb.plant_mel(compute_P(rho0, theta0))
            Jp = np.zeros((3, 2))
            Jp[:, 0] = (fb.plant_mel(compute_P(rho0 + h, theta0)) - a0) / h
            Jp[:, 1] = (fb.plant_mel(compute_P(rho0, theta0 + h)) - a0) / h
            self.plan[wid] = {
                "x0": x0, "a_star": a_star, "rho0": rho0, "theta0": theta0,
                "J": Jp, "c": np.zeros(3), "d": np.zeros(2),
                "sv": np.linalg.svd(Jp, compute_uv=False).tolist(),
            }
        if shared_channel:
            shared_c = np.zeros(3)
            for wid in self.wids:
                self.plan[wid]["c"] = shared_c

    def produce(self, wid):
        p = self.plan[wid]
        rho = float(np.clip(p["rho0"] + p["d"][0], *self.RHO_BOUNDS))
        theta = p["theta0"] + p["d"][1]
        x = compute_P(rho, theta)
        p["x_last"] = x
        a = fb.plant_mel(x)
        return x, a

    def _operating_point(self, wid):
        p = self.plan[wid]
        rho = float(np.clip(p["rho0"] + p["d"][0], *self.RHO_BOUNDS))
        theta = p["theta0"] + p["d"][1]
        return rho, theta

    def perceive(self, wid, a_heard):
        p = self.plan[wid]
        rho, theta = self._operating_point(wid)
        a_pred = (p["a_star"] + p["J"] @ (np.array([rho, theta])
                                          - np.array([p["rho0"], p["theta0"]]))
                  + p["c"])
        p["c"] += self.r_c * (np.asarray(a_heard, float) - a_pred)
        Jp = p["J"]
        A = self.alpha_A * (Jp.T @ Jp) + self.kappa * np.eye(2)
        rhs = -self.alpha_A * (Jp.T @ p["c"])
        d_star = np.linalg.solve(A, rhs)
        d_star = np.clip(d_star, -self.clip_delta, self.clip_delta)
        p["d"] = (1.0 - self.eta) * p["d"] + self.eta * d_star

    def trial(self, wid, bias_mel):
        p = self.plan[wid]
        x, a = self.produce(wid)
        a_heard = a + np.asarray(bias_mel, float)
        self.perceive(wid, a_heard)
        rho, theta = self._operating_point(wid)
        a_pred = (p["a_star"] + p["J"] @ (np.array([rho, theta])
                                          - np.array([p["rho0"], p["theta0"]]))
                  + p["c"])
        return {"trial": 0, "produced_mel": a, "heard_mel": a_heard,
                "pred_mel": a_pred,
                "delta_norm": float(np.linalg.norm(p["d"]))}


sv_ref = np.linalg.svd(spA.plan["b\u025bd"]["J"], compute_uv=False).tolist()
log(f"  param-loop singular values: {[round(v, 1) for v in sv_ref]} "
    f"(article: 185, 58)")
log(f"  polar-loop singular values: "
    f"{[round(v, 1) for v in PolarLoopSpeaker(['b\u025bd']).plan['b\u025bd']['sv']]} "
    f"(article: 479, 132)")


def dF1_series(logs, wid, sp):
    return np.array([e["produced_mel"][0] - sp.plan[wid]["a_star"][0]
                     for e in logs[wid]])


# --- kappa_pol calibration: same procedure as the 7-DOF loop, same 27%
#     target. The article states kappa_pol = 150,000 for its build; this
#     consumer-side reconstruction calibrates its own value and reports
#     both (README documents the difference). ---
TARGET_PCT = 26.9


def polar_comp_at(kappa):
    sp = PolarLoopSpeaker(["b\u025bd"], kappa=kappa)
    lg = fb.run_article_protocol(sp, {"b\u025bd": +1.0}, NB, NR, NH, NW,
                                 MAXB, seed=1)
    s = dF1_series(lg, "b\u025bd", sp)
    return 100.0 * (-hold_tail(s)) / MAXB


log("  calibrating kappa_pol on the 26.9% target (bisection, seed 1)")
lo, hi = 20000.0, 900000.0
for _ in range(9):
    mid = 0.5 * (lo + hi)
    c = polar_comp_at(mid)
    log(f"    kappa_pol = {mid:9.0f} -> {c:.1f}%")
    if c > TARGET_PCT:
        lo = mid
    else:
        hi = mid
KAPPA_POL_CAL = round(0.5 * (lo + hi))
log(f"  retained kappa_pol = {KAPPA_POL_CAL} (article build: 150,000)")

# --- A at both levels (same protocol, same seed) ---
log("  simulation A, polar level (calibrated kappa_pol, seed 1)")
spAp = PolarLoopSpeaker(["b\u025bd"], kappa=KAPPA_POL_CAL)
recAp = Recorder(spAp, dkey="d")
logAp = fb.run_article_protocol(spAp, {"b\u025bd": +1.0}, NB, NR, NH, NW,
                                MAXB, seed=1)
sAp = dF1_series(logAp, "b\u025bd", spAp)
compAp = 100.0 * (-hold_tail(sAp)) / MAXB
washAp = wash_tail(sAp)
log(f"  polar A hold: {hold_tail(sAp):+.1f} mels ({compAp:.1f}% | article:"
    f" 26.9%) washout {washAp:+.1f} (article: -34.6)")

# --- B at both levels ---
log("  simulation B, polar level (seed 2)")
spBp = PolarLoopSpeaker(widsB, kappa=KAPPA_POL_CAL)
logBp = fb.run_article_protocol(spBp, {"b\u025bd": +1.0, "g\u025bd": -1.0,
                                       "d\u025bd": 0.0},
                                NB, NR, NH, NW, MAXB, seed=2)
hBp = {w: hold_tail(dF1_series(logBp, w, spBp)) for w in widsB}
diffBp = hBp["b\u025bd"] - hBp["g\u025bd"]
log(f"  polar B hold: " + " / ".join(f"{w} {hBp[w]:+.1f}" for w in widsB)
    + f" -> differential {diffBp:.1f} (article: 66.5)")

# --- C at both levels ---
log("  simulation C, polar level (shared channel, seed 3)")
spCp = PolarLoopSpeaker(widsC, word_of={w: "b\u025bd" for w in widsC},
                        kappa=KAPPA_POL_CAL, shared_channel=True)
logCp = fb.run_article_protocol(spCp, {"b\u025bd#1": +1.0, "b\u025bd#2": -1.0,
                                       "b\u025bd#3": 0.0},
                                NB, NR, NH, NW, MAXB, seed=3)
hCp = {w: hold_tail(dF1_series(logCp, w, spCp)) for w in widsC}
diffCp = hCp["b\u025bd#1"] - hCp["b\u025bd#2"]
log(f"  polar C differential: {diffCp:.1f} (article: 0.9)")

# --- E4: transfer of the trained correction to untrained words ---
log("  E4 transfer (train bEd +125, apply verbatim to dEb gEz dEg)")
untrained = ["d\u025bb", "g\u025bz", "d\u025bg"]
# trained corrections: means over the same measurement window as the
# hold signatures (last 10 hold trials)
delta_train = delta_hold                                          # 7-DOF
d_train = np.mean([r["delta"] for r in recAp.by_wid("b\u025bd")[
    NB + NR + NH - 10: NB + NR + NH]], axis=0)                    # 2-DOF
log(f"  trained corrections: |delta| = {np.linalg.norm(delta_train):.3f} "
    f"(param), polar (d rho, d theta) = ({d_train[0]:+.4f}, {d_train[1]:+.4f})")

e4_param, e4_polar = [], []
M = np.column_stack([G, H])
for w in untrained:
    x0 = fb.extract_plan(w)
    a0 = fb.plant_mel(x0)
    e4_param.append(float(fb.plant_mel(x0 + delta_train)[0] - a0[0]))
    # polar: each word has its own operating point; the same trained
    # (d rho, d theta) is re-projected through compute_P per word
    uv, *_ = np.linalg.lstsq(M, x0 - OMEGA, rcond=None)
    rho0 = float(np.clip(np.linalg.norm(uv), *PolarLoopSpeaker.RHO_BOUNDS))
    theta0 = float(np.mod(np.arctan2(uv[1], uv[0]), 2 * np.pi))
    rho = float(np.clip(rho0 + d_train[0], *PolarLoopSpeaker.RHO_BOUNDS))
    xw = compute_P(rho, theta0 + d_train[1])
    e4_polar.append(float(fb.plant_mel(xw)[0] - a0[0]))
    log(f"  E4 {w}: param {e4_param[-1]:+.1f} | polar {e4_polar[-1]:+.1f} mels")

trained_param = holdA
trained_polar = hold_tail(sAp)


def e4_stats(vals, trained):
    vals = np.array(vals)
    return {"mean": r2(float(vals.mean())),
            "sd": r2(float(vals.std(ddof=1))),
            "range": r2(float(vals.max() - vals.min())),
            "ratio": r2(float(abs(vals.mean()) / abs(trained))),
            "vals": [r2(v) for v in vals]}


data_levels = {
    "meta": {
        "kappa": KAPPA, "kappaPolar": KAPPA_POL_CAL,
        "kappaPolarArticle": 150000,
        "svParam": [r2(v) for v in sv_ref],
        "svPolar": [r2(v) for v in spAp.plan["b\u025bd"]["sv"]],
        "trainedDf1": {"param": r2(trained_param), "polar": r2(trained_polar)},
        "message": "The battery is level-blind; generalization is not.",
    },
    "simA": {"param": [r2(v) for v in dA_prod], "polar": [r2(v) for v in sAp],
             "t": list(range(1, NB + NR + NH + NW + 1)),
             "phaseBounds": [NB, NB + NR, NB + NR + NH, NB + NR + NH + NW]},
    "signatures": {
        "compensation": {"param": r2(compA), "polar": r2(compAp)},
        "afterEffect": {"param": r2(washA), "polar": r2(washAp)},
        "differential": {"param": r2(abs(diffB)), "polar": r2(abs(diffBp))},
        "control": {"param": r2(abs(diffC)), "polar": r2(abs(diffCp))},
    },
    "e4": {
        "words": untrained,
        "param": e4_stats(e4_param, trained_param),
        "polar": e4_stats(e4_polar, trained_polar),
        "article": {
            "param": [-23.1, -27.9, -24.1],
            "polar": [-64.2, -8.3, 14.3],
        },
    },
}
write_js("data_levels.js", "levels", data_levels)
log(f"  E4 param: {[round(v, 1) for v in e4_param]} (article: -23.1 -27.9 -24.1)")
log(f"  E4 polar: {[round(v, 1) for v in e4_polar]} (article: -64.2 -8.3 +14.3)")

log("ALL ASSETS GENERATED OK")
