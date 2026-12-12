"""Utilitários compartilhados: paleta do portfólio, fontes embutidas e medição de texto."""
import base64
import os
from functools import lru_cache

from fontTools.ttLib import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "fonts")

# Paleta do portfólio (css/styles.css)
C = {
    "bg": "#07080B",
    "bg2": "#0C0E13",
    "surface": "#10131A",
    "line": "#1C212B",
    "line2": "#2A303C",
    "text": "#F2F4F8",
    "body": "#C8CED9",
    "muted": "#8A93A3",
    "dim": "#555E6E",
    "accent": "#4C7DFF",
    "accent2": "#7FA2FF",
    "ok": "#3DDC97",
}

SANS = "'Inter Tight',system-ui,'Segoe UI',sans-serif"
MONO = "'Geist Mono',ui-monospace,Consolas,monospace"

FACES = {
    ("Inter Tight", 900): "InterTight-900.woff2",
    ("Inter Tight", 600): "InterTight-600.woff2",
    ("Inter Tight", 500): "InterTight-500.woff2",
    ("Geist Mono", 400): "GeistMono-400.woff2",
    ("Geist Mono", 500): "GeistMono-500.woff2",
}


def font_css(*faces):
    """@font-face embutido (data URI) — funciona dentro de <img> no GitHub."""
    out = []
    for fam, w in faces:
        data = base64.b64encode(open(os.path.join(FONTS, FACES[(fam, w)]), "rb").read()).decode()
        out.append(
            f"@font-face{{font-family:'{fam}';font-weight:{w};font-style:normal;"
            f"src:url(data:font/woff2;base64,{data}) format('woff2');}}"
        )
    return "".join(out)


@lru_cache(None)
def _font(fam, w):
    f = TTFont(os.path.join(FONTS, FACES[(fam, w)]))
    return f.getBestCmap(), f["hmtx"].metrics, f["head"].unitsPerEm


def advances(text, fam, w, size, spacing=0.0):
    """Largura de cada caractere (sem kerning) em px."""
    cmap, hmtx, upm = _font(fam, w)
    res = []
    for ch in text:
        g = cmap.get(ord(ch))
        adv = hmtx[g][0] if g else upm * 0.6
        res.append(adv / upm * size + spacing)
    return res


def width(text, fam, w, size, spacing=0.0):
    a = advances(text, fam, w, size, spacing)
    return sum(a) - (spacing if a else 0)


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def f(x):
    return f"{x:.3f}".rstrip("0").rstrip(".") or "0"


def kicker(x, y, idx, label, size=15):
    """Rótulo de seção no estilo do portfólio: 01 ——— RÓTULO"""
    lx = x + width(idx, "Geist Mono", 500, size, size * 0.14) + 14
    tx = lx + 34 + 14
    return (
        f'<text x="{f(x)}" y="{f(y)}" font-family="{MONO}" font-weight="500" font-size="{size}" '
        f'letter-spacing="{f(size * 0.14)}" fill="{C["accent"]}">{esc(idx)}</text>'
        f'<rect x="{f(lx)}" y="{f(y - size * 0.32)}" width="34" height="1" fill="{C["line2"]}"/>'
        f'<text x="{f(tx)}" y="{f(y)}" font-family="{MONO}" font-weight="500" font-size="{size}" '
        f'letter-spacing="{f(size * 0.14)}" fill="{C["muted"]}">{esc(label.upper())}</text>'
    )


def live_dot(cx, cy, r=5):
    """Ponto verde 'ao vivo' com pulso, como o .dot do portfólio."""
    return (
        f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{r}" fill="none" stroke="{C["ok"]}" stroke-width="2">'
        f'<animate attributeName="r" values="{r};{r * 2.6}" dur="2s" repeatCount="indefinite"/>'
        f'<animate attributeName="opacity" values="0.6;0" dur="2s" repeatCount="indefinite"/></circle>'
        f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{r}" fill="{C["ok"]}"/>'
    )


EASE ='calcMode="spline" keyTimes="0;1" keySplines=".16 1 .3 1"'
