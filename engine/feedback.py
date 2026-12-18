# -*- coding: utf-8 -*-
"""
feedback.py — Auditory closed-loop speaker on top of the synthSYL pipeline.

OVERLAY PATCH: this module does NOT embed a copy of timit-to-maeda.
It imports `synthSYL` and `vlam` from an existing installation of the
FBerthommier/timit-to-maeda repository, located (in order) via:
  1. the TIMIT_TO_MAEDA_HOME environment variable,
  2. a `timit-to-maeda` checkout next to the patch directory
     (sibling of the patch root) or inside it.

The synthSYL pipeline (open-loop, feedforward) plays the role of the
"plant". On top of it, this module implements the paradigm of Elie,
Šimko & Turk (JASA 160, 1450–1464, 2026), where the perturbation is
AUDITORY (an F1 shift in mels applied to the heard feedback); the
articulatory plant itself is never biased.

Closed-loop speaker (`ClosedLoopSpeaker`), reproducing the article's
figure 1 sequence:

    produce   x = clip(x0_w + Δ_w, ±3)          (plan + correction)
    act       a = plant(x)                      (mels, real plant)
    hear      a_perc = a + b_w(t)               (shifted output)
    predict   â(x) = a*_w + J_w·(x − x0_w) + c_w
    learn     c_w ← c_w + r_c·(a_perc − â)      (LMS on the shift)
    correct   Δ_w ← (1−η)·Δ_w + η·Δ*            (damped Gauss–Newton)

where Δ* solves (α_A·JᵀJ + κI)·Δ* = −α_A·Jᵀ·c_w: the motor correction
cancels the part of the shift absorbed by the predictor, braked by the
effort cost κ — hence PARTIAL compensation (as in humans, ≈50%, or the
25–30% human band after recalibration), not total.

The word-specific contextual channel c_w is what makes differential
adaptation possible (article, fig. 6). With shared_channel=True,
several tokens share the same channel and can no longer be told apart
(article, fig. 7).
"""

from __future__ import annotations

import os
import sys

import numpy as np


def _locate_timit_to_maeda() -> str:
    """Locate a timit-to-maeda installation and put it on sys.path."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = []
    env = os.environ.get("TIMIT_TO_MAEDA_HOME")
    if env:
        candidates.append(env)
    candidates.append(os.path.join(os.path.dirname(here), "timit-to-maeda"))
    candidates.append(os.path.join(here, "timit-to-maeda"))
    for c in candidates:
        if os.path.isdir(os.path.join(c, "synthSYL")) and \
                os.path.isfile(os.path.join(c, "vlam.py")):
            if c not in sys.path:
                sys.path.insert(0, c)
            return c
    raise ImportError(
        "timit-to-maeda not found. Clone https://github.com/"
        "FBerthommier/timit-to-maeda and point the TIMIT_TO_MAEDA_HOME "
        "environment variable to the checkout (searched: "
        + "; ".join(candidates) + ")")


_MAEDA_HOME = _locate_timit_to_maeda()

from synthSYL import panphon_pipeline          # noqa: E402
from vlam import VlamState, evaluate_frame, SynthConfig  # noqa: E402


# ════════════════════════════════════════════════════════════════════
# 0. Engine pin — reproducibility of the archived campaign results
# ════════════════════════════════════════════════════════════════════
# The archived results (results_kappa8000/, results_kappa25154/) were
# produced with the timit-to-maeda engine at commit 12ee821.  The
# 2026-12-18 "without-hold" merge on upstream main (GEOMETRY_HOLDS
# removes the silent word-end holds) shortens every synthesized word
# (e.g. /bød/: 128 -> 112 frames) and shifts extract_plan by up to
# 0.745 Maeda units, which would change the adaptation curves.  See
# REPRODUCIBILITY.md at the repository root.
ENGINE_PINNED_COMMIT = "12ee821"


def check_engine_commit(expected: str = ENGINE_PINNED_COMMIT) -> str:
    """Return (and print) a warning if the engine checkout is not at
    the pinned commit. Call at the top of every campaign script."""
    import subprocess
    try:
        head = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=_MAEDA_HOME, capture_output=True, text=True,
        ).stdout.strip()
    except Exception as exc:                       # pragma: no cover
        msg = (f"[engine-pin] could not determine the engine commit of "
               f"{_MAEDA_HOME} ({exc}); archived results require "
               f"{expected} - see REPRODUCIBILITY.md")
        print(msg)
        return msg
    if head == expected:
        msg = f"[engine-pin] OK - engine at {head} (pinned)"
    else:
        msg = (f"[engine-pin] WARNING - engine is at {head}, the "
               f"archived campaign results require {expected} "
               f"(without-hold merge changes extract_plan by up to "
               f"0.745 Maeda units - see REPRODUCIBILITY.md)")
    print(msg, flush=True)
    return msg


# ════════════════════════════════════════════════════════════════════
# 1. Plant: frame-by-frame acoustic evaluation (VLAM)
# ════════════════════════════════════════════════════════════════════

_CFG = SynthConfig()
_SPS = 200  # audio samples per Maeda frame (20 kHz / 100 Hz)


def formants_of(P: np.ndarray) -> np.ndarray:
    """Formants (F1,F2,F3) of a 7-parameter Maeda vector."""
    state = VlamState.initial()
    _, _, f1, f2, f3 = evaluate_frame(state, np.asarray(P, dtype=float),
                                      0.75, _CFG)
    return np.array([f1, f2, f3])


def run_pipeline(text: str, T: int = 16):
    """Direct feedforward chain (synthSYL plant)."""
    return panphon_pipeline(text, T=T)


def hz2mel(f):
    """Hz → mels."""
    return 2595.0 * np.log10(1.0 + np.asarray(f, dtype=float) / 700.0)


def mel2hz(m):
    """Mels → Hz."""
    return 700.0 * (10.0 ** (np.asarray(m, dtype=float) / 2595.0) - 1.0)


def plant_mel(P):
    """Formants (F1, F2, F3) in mels of the real VLAM plant."""
    return hz2mel(formants_of(P))


# ════════════════════════════════════════════════════════════════════
# 2. Articulatory plan of a CVC word (feedforward)
# ════════════════════════════════════════════════════════════════════

def extract_plan(word, blend=0.08):
    """Articulatory plan x0 (7,) of a CVC word via the real pipeline.

    Vowel nucleus (central 35–65% window of the trajectory) slightly
    coarticulated with the onset and coda constriction anchors: vowel
    quality depends on the consonantal context (cf. article §V B). This
    is what makes the plans distinct from one word to another for the
    same vowel.
    """
    result = run_pipeline(word)
    P = result.Pval
    n = P.shape[0]
    half = n // 2
    first, lastc = word[0], word[-1]

    def anchor(c, lo, hi):
        seg = P[lo:hi]
        if c in "bp":
            k = np.argmin(seg[:, 5])       # labial occlusion
        elif c in "dt":
            k = np.argmax(seg[:, 3])       # coronal
        elif c in "gk":
            k = np.argmin(seg[:, 1])       # dorsal
        elif c in "zs":
            k = np.argmax(np.abs(seg[:, 3]))
        else:
            k = np.argmax(np.abs(seg).sum(axis=1))
        return P[lo + int(k)]

    onset = anchor(first, 0, half)
    coda = anchor(lastc, half, n)
    nucleus = P[int(n * 0.35): int(n * 0.65)].mean(axis=0)
    return (1.0 - blend) * nucleus + blend * 0.5 * (onset + coda)


# ════════════════════════════════════════════════════════════════════
# 3. Closed-loop speaker — paradigm of the article (Elie, Šimko & Turk,
#    JASA 160, 1450–1464, 2026): AUDITORY perturbation in mels on F1,
#    per-word contextual channels, partial compensation via the
#    effort cost κ
# ════════════════════════════════════════════════════════════════════

class ClosedLoopSpeaker:
    """Closed-loop artificial speaker — paradigm of the article.

    The experimental setup shifts the HEARD auditory feedback (mels on
    F1); the real plant (VLAM) is not modified. The loop reproduces the
    article's sequence (its figure 1) — see module docstring.
    """

    def __init__(self, wids, word_of=None, blend=0.08, kappa=30.0,
                 r_c=0.02, eta=0.05, clip_delta=0.8, alpha_A=0.7,
                 shared_channel=False):
        self.wids = list(wids)
        self.kappa = kappa
        self.r_c = r_c
        self.eta = eta
        self.clip_delta = clip_delta
        self.alpha_A = alpha_A
        self.plan = {}
        for wid in self.wids:
            base = (word_of or {}).get(wid, wid)
            x0 = extract_plan(base, blend=blend)
            a_star = plant_mel(x0)
            J = self._jac(x0)
            self.plan[wid] = {
                "x0": x0, "a_star": a_star, "J": J,
                "c": np.zeros(3), "delta": np.zeros(7),
                "x_last": x0.copy(),
            }
        if shared_channel:
            shared_c = np.zeros(3)
            for wid in self.wids:
                self.plan[wid]["c"] = shared_c   # same shared object

    @staticmethod
    def _jac(x0, h=0.05):
        """(3×7) Jacobian of the real plant at x0 by finite differences."""
        a0 = plant_mel(x0)
        J = np.zeros((3, 7))
        for i in range(7):
            xp = x0.copy()
            xp[i] += h
            J[:, i] = (plant_mel(xp) - a0) / h
        return J

    def _a_pred(self, wid, x):
        p = self.plan[wid]
        return p["a_star"] + p["J"] @ (x - p["x0"]) + p["c"]

    def produce(self, wid):
        """Production: plan + correction → real plant (mels)."""
        p = self.plan[wid]
        x = np.clip(p["x0"] + p["delta"], -3.0, 3.0)
        p["x_last"] = x
        a = plant_mel(x)
        return x, a

    def perceive(self, wid, a_heard):
        """Reception of an output from the device (shifted or not).

        First updates the contextual channel c_w (LMS on the executed
        plan / heard feedback pair), then the motor correction Δ_w by
        damped Gauss–Newton through the predictor.
        """
        p = self.plan[wid]
        a_pred = self._a_pred(wid, p["x_last"])
        p["c"] += self.r_c * (np.asarray(a_heard, dtype=float) - a_pred)
        J = p["J"]
        A = self.alpha_A * (J.T @ J) + self.kappa * np.eye(7)
        rhs = -self.alpha_A * (J.T @ p["c"])
        delta_star = np.linalg.solve(A, rhs)
        delta_star = np.clip(delta_star, -self.clip_delta, self.clip_delta)
        p["delta"] = (1.0 - self.eta) * p["delta"] + self.eta * delta_star

    def trial(self, wid, bias_mel):
        """Full trial: production → shift → perception/correction."""
        x, a = self.produce(wid)
        a_heard = a + np.asarray(bias_mel, dtype=float)
        self.perceive(wid, a_heard)
        return {"produced_mel": a, "heard_mel": a_heard,
                "pred_mel": self._a_pred(wid, x),
                "delta_norm": float(np.linalg.norm(self.plan[wid]["delta"]))}


def phase_bias_schedule(t, n_baseline=30, n_ramp=30, n_hold=90,
                        max_bias=125.0):
    """Amplitude of the auditory shift (mels) at trial t (1-indexed).

    30/30/90/30 protocol of the article: baseline, linear ramp, hold,
    washout.
    """
    if t <= n_baseline:
        return 0.0
    if t <= n_baseline + n_ramp:
        return max_bias * (t - n_baseline) / n_ramp
    if t <= n_baseline + n_ramp + n_hold:
        return max_bias
    return 0.0


def run_article_protocol(speaker, bias_signs, n_baseline=30, n_ramp=30,
                         n_hold=90, n_wash=30, max_bias=125.0, seed=0):
    """Full protocol of the article on the closed-loop speaker.

    bias_signs : dict wid → sign (or 0) of the F1 shift (mels). In
    multi-word runs, each trial is a block: production of each word in
    a pseudo-random order without immediate repetition. Returns
    {wid: [log per trial]}.
    """
    rng = np.random.default_rng(seed)
    wids = list(bias_signs.keys())
    n_total = n_baseline + n_ramp + n_hold + n_wash
    logs = {wid: [] for wid in wids}
    prev = None
    for t in range(1, n_total + 1):
        amp = phase_bias_schedule(t, n_baseline, n_ramp, n_hold, max_bias)
        order = list(wids)
        rng.shuffle(order)
        while len(order) > 1 and order[0] == prev:
            rng.shuffle(order)
        for wid in order:
            b = np.array([bias_signs[wid] * amp, 0.0, 0.0])
            logs[wid].append({"trial": t, **speaker.trial(wid, b)})
        prev = order[-1]
    return logs
