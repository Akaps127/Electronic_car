"""Shared figure style. Every figure in the project calls setup() and uses these colors.

Rules live in docs/07_reporting_principles.md section 9.
Grade colors: validated with the dataviz palette checker (all-pairs CVD dE >= 9.2, 2026-11-08).
Aqua (#1baf7a) is below 3:1 contrast on white -> always add a direct text label next to it.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt

# Grade colors (fixed: same grade = same color everywhere)
GRADE_COLORS = {"RM": "#2a78d6", "RC": "#eb6834", "RU": "#1baf7a"}
GRADE_LABELS = {"RM": "재제조", "RU": "재사용", "RC": "재활용"}

# Policy colors: baseline gray, proposals in fixed categorical order, upper bound dashed gray
CATEGORICAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
BASELINE_GRAY = "#8a8986"
# Highlight colors for non-grade categories (avoid grade hues so "same color = same meaning" holds)
HIGHLIGHT = ["#6250d6", "#008300"]  # violet, green
POLICY_COLORS = {
    "P0": BASELINE_GRAY,
    "P1": CATEGORICAL[0],
    "P2": CATEGORICAL[1],
    "P3": CATEGORICAL[2],
    "P4": CATEGORICAL[3],
    "P5": CATEGORICAL[4],
    "UB": BASELINE_GRAY,  # perfect-information upper bound, draw dashed
}

# Sequential (magnitude): one blue hue, light -> dark
SEQ_BLUE = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
# Diverging (+/-): blue <-> red through a neutral gray
DIVERGING = ["#184f95", "#3987e5", "#9ec5f4", "#f0efec", "#f2a8a7", "#e66767", "#b8302f"]

TEXT_PRIMARY = "#0b0b0b"
TEXT_SECONDARY = "#52514e"
GRID = "#e4e3df"
SURFACE = "#fcfcfb"

FIG_DIR = Path("reports/figures")


KOREAN_FONTS = ["Malgun Gothic", "AppleGothic", "NanumGothic", "Noto Sans CJK KR"]


def _installed_fonts() -> list[str]:
    from matplotlib import font_manager
    have = {f.name for f in font_manager.fontManager.ttflist}
    found = [f for f in KOREAN_FONTS if f in have]
    return found + ["DejaVu Sans"]  # only installed fonts -> no findfont warnings


def setup() -> None:
    """Apply the project style to matplotlib (Korean font, thin marks, quiet grid)."""
    mpl.rcParams.update({
        "font.family": _installed_fonts(),
        "axes.unicode_minus": False,
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "figure.dpi": 110,
        "savefig.dpi": 300,
        "font.size": 10,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.labelcolor": TEXT_SECONDARY,
        "axes.edgecolor": GRID,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.grid.axis": "y",
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "xtick.color": TEXT_SECONDARY,
        "ytick.color": TEXT_SECONDARY,
        "lines.linewidth": 2.0,
        "lines.markersize": 6,
        "legend.frameon": False,
        "axes.prop_cycle": mpl.cycler(color=CATEGORICAL),
    })


def titled(ax, conclusion: str, subtitle: str = "") -> None:
    """Title = the conclusion sentence; subtitle = what is plotted."""
    ax.set_title(conclusion, color=TEXT_PRIMARY, pad=22 if subtitle else 8)
    if subtitle:
        ax.text(0, 1.02, subtitle, transform=ax.transAxes, color=TEXT_SECONDARY, fontsize=9, va="bottom")


def source_note(fig, text: str) -> None:
    """Bottom-right source / result-ID note (e.g. 'F11, R-012')."""
    # below the x-axis label (tight bbox keeps it), so it never collides with axis text
    fig.text(0.99, -0.02, text, ha="right", va="top", fontsize=8, color=TEXT_SECONDARY)


def save(fig, name: str, fig_dir: Path | str = FIG_DIR) -> Path:
    """Save PNG (300 dpi) and SVG. name like 'fig5-01_straddle_by_threshold'."""
    d = Path(fig_dir)
    d.mkdir(parents=True, exist_ok=True)
    png = d / f"{name}.png"
    fig.savefig(png, bbox_inches="tight")
    fig.savefig(d / f"{name}.svg", bbox_inches="tight")
    return png
