# -*- coding: utf-8 -*-
"""
build_docs.py — Single-chain build for the two documents:
LaTeX source -> tectonic -> clean body PDF -> cover page -> final PDF.

Covers are rebuilt on every run (the tectonic output never contains one),
so recompiling never loses the cover again. Page counts in the cover
footers are computed from the fresh body.

Usage (run with the project venv interpreter, matplotlib + pypdf needed):
    python build_docs.py            # build all documents
    python build_docs.py --no-tex   # skip tectonic, re-cover existing bodies
"""

import io
import os
import subprocess
import sys
import textwrap

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8',
                              errors='replace')

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from pypdf import PdfReader, PdfWriter

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = os.path.join(os.environ.get('TEMP', HERE), 'doc_build')
TECTONIC = os.environ.get('TECTONIC', r'C:\Users\berthomf\tectonic\tectonic.exe')

BG, GOLD = '#1b2431', '#b39b56'
TITLE_C, BODY_C, MUTE_C = '#f2eee3', '#b9c0cc', '#8f97a6'
W, H = 8.27, 11.69  # A4 inches

DOCS = [
    {
        'name': 'document 1 — didactic',
        'tex': 'Didactic_Article_main.tex',
        'pdf': 'Didactic_Article_closedloop.pdf',
        'kicker': 'D I D A C T I C   D O C U M E N T   ·   S E N S O R I M O T O R'
                  '   A D A P T A T I O N   O F   S P E E C H',
        'title': ['A Closed-Loop Speaker on the', 'timit-to-maeda Pipeline'],
        'abstract': (
            'Auditory-feedback adaptation built, benchmarked, and calibrated '
            'on human data. A compact computational speaker whose plant is a '
            'real articulatory–acoustic chain (synthSYL plans, VLAM '
            'transmission-line physics) and whose learned component is a '
            'purpose-built affine sensory predictor. The four benchmark '
            'simulations of the reference study are followed point by point '
            'under their exact protocol, then confronted with published human '
            'measurements: a one-parameter calibration (κ = 8,000 → '
            'κ* = 25,154) brings every signature into the measured range, '
            'with trajectory figures from the engine itself and replayable '
            'numbers throughout.\n\n'
            'Includes the homophone condition of the reference study as an '
            'explicit, quantified limit (simulation E5).'),
        'tags': ['Self-contained technical document',
                 'Engine: FBerthommier/timit-to-maeda (synthSYL + vlam, MIT license)',
                 'Reference model: Elie, Šimko & Turk, JASA 160, 1450–1464 (2026)'],
    },
    {
        'name': 'document 2 — Berthommier analysis',
        'tex': 'Berthommier_Analysis_main.tex',
        'pdf': 'Berthommier_Analysis_main.pdf',
        'kicker': 'C O O R D I N A T I O N - M O D E L   A N A L Y S I S   ·  '
                  '  S E N S O R I M O T O R   A D A P T A T I O N',
        'title': ['Reading a Closed-Loop Speaker', "through Berthommier's",
                  'Coordination Model'],
        'abstract': (
            'Where feedback acts and where it travels. The calibrated '
            'closed-loop speaker is read in Berthommier\'s coordination '
            'representation — the vowel cycle, the two group ellipses and the '
            'hyoid axis that organize the plant\'s own projection. A twin '
            'loop acting at the polar gestural level (2 DOF) reproduces the '
            'standard battery exactly: the classical signatures are '
            'level-blind, and transfer to untrained words discriminates, '
            'ruling for the parameter level. Projected on the vowel '
            'manifold, the correction is a small tangential rotation along '
            'the vowel cycle — the ellipses are traversed, not abandoned.'),
        'tags': ['Companion document to the Didactic Document (document 1)',
                 'Engine: FBerthommier/timit-to-maeda (synthSYL + vlam, MIT license)',
                 'Coordination model: F. Berthommier, JEP-TALN-RECITAL 2024, 541–548'],
    },
]


def run_tectonic(tex, outdir):
    if not os.path.isfile(TECTONIC):
        raise SystemExit(f'tectonic not found at {TECTONIC} '
                         '(override with the TECTONIC env var)')
    os.makedirs(outdir, exist_ok=True)
    r = subprocess.run([TECTONIC, os.path.join(HERE, tex),
                        '--outdir', outdir],
                       capture_output=True, text=True)
    body = os.path.join(outdir, tex.replace('.tex', '.pdf'))
    if r.returncode != 0 or not os.path.isfile(body):
        print(r.stdout[-2000:], r.stderr[-2000:])
        raise SystemExit(f'tectonic failed for {tex}')
    return body


def make_cover(cover_pdf, doc, npages):
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0, 0, 1, 1]); ax.axis('off')
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.add_patch(plt.Rectangle((0, 0), 1, 1, color=BG))
    ax.plot([0.075, 0.075], [0.06, 0.94], color=GOLD, lw=2.2)
    ax.text(0.105, 0.875, doc['kicker'], color=GOLD, fontsize=10.5,
            family='DejaVu Sans')
    y = 0.775
    for line in doc['title']:
        ax.text(0.105, y, line, color=TITLE_C, fontsize=23,
                family='DejaVu Serif', weight='bold')
        y -= 0.050
    wrapped = '\n'.join(textwrap.wrap(doc['abstract'], width=68))
    ax.text(0.105, 0.52, wrapped, color=BODY_C, fontsize=11.5,
            family='DejaVu Sans', va='top', linespacing=1.65)
    yt = 0.20
    for tag in doc['tags']:
        ax.text(0.105, yt, tag, color=MUTE_C, fontsize=9.5,
                family='DejaVu Sans')
        yt -= 0.028
    ax.plot([0.105, 0.86], [0.115, 0.115], color='#3a4658', lw=0.8)
    ax.text(0.105, 0.085, 'DECEMBER 2026', color=MUTE_C, fontsize=9.5,
            family='DejaVu Sans')
    ax.text(0.86, 0.085, f'ENGLISH (US) · {npages} PAGES', color=MUTE_C,
            fontsize=9.5, family='DejaVu Sans', ha='right')
    with PdfPages(cover_pdf) as pp:
        pp.savefig(fig)
    plt.close(fig)


def build(doc, no_tex=False):
    out_pdf = os.path.join(HERE, doc['pdf'])
    if no_tex and os.path.isfile(out_pdf):
        body_pdf = out_pdf
    else:
        body_pdf = run_tectonic(doc['tex'], TMP)
    n_body = len(PdfReader(body_pdf).pages)
    cover_pdf = os.path.join(TMP, '_cover.pdf')
    make_cover(cover_pdf, doc, n_body + 1)
    w = PdfWriter()
    w.add_page(PdfReader(cover_pdf).pages[0])
    for p in PdfReader(body_pdf).pages:
        w.add_page(p)
    with open(out_pdf, 'wb') as f:
        w.write(f)
    n = len(PdfReader(out_pdf).pages)
    print(f"[ok] {doc['name']}: {doc['pdf']} — {n} pages "
          f'(body {n_body} + cover)')


def main():
    no_tex = '--no-tex' in sys.argv
    os.makedirs(TMP, exist_ok=True)
    for doc in DOCS:
        build(doc, no_tex)


if __name__ == '__main__':
    main()
