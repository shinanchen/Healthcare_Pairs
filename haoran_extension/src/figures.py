"""Publication figures from the completed, frozen extension's saved results.

No backtests, rescaling, parameter choices or performance transformations are
performed here. Source tables remain in decimal P&L per fixed reference capital
C. Multiplication by 100 is only for chart labels; cumulative P&L is a sum.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np
import pandas as pd


_MODELS = ("FF5", "FF7")
_COLORS = {"FF5": "#245F86", "FF7": "#BD5C16"}
_MODEL_LABELS = {"FF5": "FF5 baseline", "FF7": "FF5 + 2 extension"}
_GROUPS = {
    "biotech": "Biotechnology",
    "pharma": "Pharmaceuticals",
    "medtech": "Medical technology",
    "tools": "Life science tools",
    "services": "Health care services",
    "hctech": "Health care technology",
}
_STRESSES = {
    "unit": "Base case",
    "delay_two_closes": "+1 close\nexecution delay",
    "double_half_spread": "2× half-spread",
    "hard_borrow": "Hard borrow\n300 / 100 bp",
    "combined": "Combined\nstress",
}


def _require_columns(frame: pd.DataFrame, columns: list[str], source: Path) -> None:
    missing = set(columns).difference(frame.columns)
    if missing:
        raise ValueError(f"{source}: missing columns {sorted(missing)}")


def _summary_row(summary: pd.DataFrame, book: str, period: str) -> pd.Series:
    rows = summary.loc[summary["book"].eq(book) & summary["period"].eq(period)]
    if len(rows) != 1:
        raise ValueError(f"Expected exactly one summary row for {book}, {period}; found {len(rows)}")
    return rows.iloc[0]


def _finite(values: np.ndarray, description: str) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    if not np.isfinite(values).all():
        raise ValueError(f"Nonfinite values in {description}; figures require completed results")
    return values


def _figure(title: str, subtitle: str, *, horizontal: bool = False):
    fig, ax = plt.subplots(figsize=(11.8, 6.7))
    fig.subplots_adjust(left=0.225 if horizontal else 0.105, right=0.97,
                        bottom=0.235, top=0.79)
    fig.suptitle(title, x=0.045, y=0.965, ha="left", fontsize=18, fontweight="semibold")
    fig.text(0.045, 0.907, subtitle, ha="left", va="top", fontsize=10.5, color="#4A4A4A")
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#A6A6A6")
    ax.tick_params(length=3, color="#999999")
    ax.set_axisbelow(True)
    ax.grid(axis="x" if horizontal else "y", color="#E4E7EB", linewidth=0.7)
    return fig, ax


def _legend(ax) -> None:
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.015), ncol=2,
              frameon=False, borderaxespad=0, handlelength=2.3, columnspacing=2)


def _save(fig, directory: Path, stem: str, source_note: str) -> None:
    fig.text(0.045, 0.045, source_note, ha="left", va="bottom",
             fontsize=8.5, color="#555555", linespacing=1.45)
    fig.savefig(directory / f"{stem}.png", dpi=300, facecolor="white")
    fig.savefig(directory / f"{stem}.pdf", dpi=300, facecolor="white",
                metadata={"Title": fig._suptitle.get_text(),
                          "Subject": "Matched FF5 versus FF5+2 healthcare pairs extension",
                          "Creator": "src.figures.create_figures"})
    plt.close(fig)


def _bar_limits(ax, values: np.ndarray, *, horizontal: bool = False) -> None:
    values = _finite(values, "bar chart")
    low, high = min(0.0, float(values.min())), max(0.0, float(values.max()))
    span = high - low
    if span == 0:
        span = 1.0
    limits = (low - 0.19 * span, high + 0.19 * span)
    (ax.set_xlim if horizontal else ax.set_ylim)(*limits)


def _vertical_bars(ax, values: np.ndarray, categories: list[str]) -> None:
    x = np.arange(len(categories), dtype=float)
    width = 0.34
    for index, model in enumerate(_MODELS):
        bars = ax.bar(x + (index - 0.5) * width, values[index], width,
                      color=_COLORS[model], label=_MODEL_LABELS[model], zorder=3)
        ax.bar_label(bars, labels=[f"{v:+.2f}%" if v != 0 else "0.00%" for v in values[index]],
                     padding=4, fontsize=9)
    ax.set_xticks(x, categories)
    ax.axhline(0, color="#505050", linewidth=0.9, zorder=2)
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))
    ax.set_ylabel("Annual P&L / fixed reference capital C (%)", labelpad=9)
    _bar_limits(ax, values)
    _legend(ax)


def create_figures(results_dir: Path) -> None:
    """Write four 300 dpi PNGs and vector PDFs from completed result tables.

    Required inputs follow ``run_extension.evaluate_books``: ``summary.csv``,
    ``group_attribution_summary.csv``, and both primary unit-buffer ``daily.csv``
    files. Missing, duplicate or nonfinite results fail explicitly. No missing
    result is filled with zero, and no input table is overwritten.
    """
    results_dir = Path(results_dir)
    summary_path = results_dir / "summary.csv"
    summary = pd.read_csv(summary_path)
    _require_columns(summary, ["book", "period", "start", "end", "gross_ret_pa",
                               "net_ret_pa", "cost_plus_borrow_pa"], summary_path)
    primary = {model: _summary_row(summary, f"buffer_{model}_unit", "followup")
               for model in _MODELS}
    development = {model: _summary_row(summary, f"buffer_{model}_unit", "development")
                   for model in _MODELS}
    for rows in (primary, development):
        if any(rows["FF5"][key] != rows["FF7"][key] for key in ("start", "end")):
            raise ValueError("The two model arms must have matching plotted sample dates")
    first_date = pd.Timestamp(development["FF5"]["start"])
    boundary = pd.Timestamp(primary["FF5"]["start"])
    last_date = pd.Timestamp(primary["FF5"]["end"])
    period_label = f"{boundary:%d %b %Y} – {last_date:%d %b %Y}"
    primary_subtitle = f"{period_label}  |  Primary absolute-z rank buffer (K = 10); fixed unit slot budgets"

    daily = {}
    for model in _MODELS:
        path = results_dir / f"buffer_{model}_unit" / "daily.csv"
        frame = pd.read_csv(path, index_col="date", parse_dates=True)
        _require_columns(frame, ["net"], path)
        if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
            raise ValueError(f"{path}: daily dates must be unique and increasing")
        daily[model] = frame.loc[first_date:last_date, "net"]
        _finite(daily[model].to_numpy(), str(path))
    if daily["FF5"].empty or not daily["FF5"].index.equals(daily["FF7"].index):
        raise ValueError("The primary daily ledgers must contain matching nonempty date indices")

    attr_path = results_dir / "group_attribution_summary.csv"
    attribution = pd.read_csv(attr_path)
    _require_columns(attribution, ["model", "period", "group", "net_pa"], attr_path)
    industry_values = []
    for model in _MODELS:
        rows = attribution.loc[attribution["model"].eq(model) & attribution["period"].eq("followup")]
        if rows["group"].duplicated().any() or set(rows["group"]) != set(_GROUPS):
            raise ValueError(f"Expected the six unique industry attribution groups for {model}")
        values = _finite(rows.set_index("group").loc[list(_GROUPS), "net_pa"].to_numpy(),
                         f"{model} industry contribution")
        if not np.isclose(values.sum(), float(primary[model]["net_ret_pa"]), rtol=1e-8, atol=1e-10):
            raise ValueError(f"{model} industry contributions do not reconcile to primary net P&L")
        industry_values.append(values * 100)
    industry_values = np.asarray(industry_values)

    cost_values = _finite(np.array([[primary[model]["gross_ret_pa"],
                                    -primary[model]["cost_plus_borrow_pa"],
                                    primary[model]["net_ret_pa"]]
                                   for model in _MODELS], dtype=float) * 100,
                          "gross / cost / net decomposition")
    if not np.allclose(cost_values[:, 0] + cost_values[:, 1], cost_values[:, 2],
                       rtol=1e-8, atol=1e-8):
        raise ValueError("Gross less trading and borrow costs must equal net P&L")
    stress_values = []
    for model in _MODELS:
        values = []
        for scenario in _STRESSES:
            row = _summary_row(summary, f"buffer_{model}_{scenario}", "followup")
            if row["start"] != primary[model]["start"] or row["end"] != primary[model]["end"]:
                raise ValueError("Stress summaries must use the same follow-up sample")
            values.append(row["net_ret_pa"])
        stress_values.append(values)
    stress_values = _finite(np.asarray(stress_values, dtype=float) * 100, "stress net P&L")

    output = results_dir / "figures"
    output.mkdir(parents=True, exist_ok=True)
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 10,
                         "axes.labelsize": 10.5, "xtick.labelsize": 9.5,
                         "ytick.labelsize": 9.5, "pdf.fonttype": 42,
                         "ps.fonttype": 42, "axes.unicode_minus": True}):
        fig, ax = _figure("Cumulative net P&L of the primary pairs strategies",
                          "FF5 versus FF5 + 2  |  Absolute-z rank buffer (K = 10); fixed unit slot budgets")
        ax.axvspan(boundary, last_date, color="#EDF2F6", alpha=0.8, zorder=0)
        for model in _MODELS:
            pnl = daily[model].cumsum() * 100
            ax.plot(pnl.index, pnl.to_numpy(), color=_COLORS[model], linewidth=1.65,
                    label=_MODEL_LABELS[model], zorder=3)
        ax.axhline(0, color="#505050", linewidth=0.85, zorder=2)
        ax.axvline(boundary, color="#6C737B", linestyle=(0, (4, 3)), linewidth=1)
        ax.text(0.02, 0.96, "Development", transform=ax.transAxes, va="top", color="#555555")
        ax.text(boundary + (last_date - boundary) * 0.05, 0.96, "Follow-up (observed)",
                transform=ax.get_xaxis_transform(), va="top", color="#555555")
        ax.set_xlim(first_date, last_date)
        locator = mdates.AutoDateLocator(minticks=6, maxticks=9)
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
        ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))
        ax.set_xlabel("Trading date")
        ax.set_ylabel("Cumulative net P&L / fixed reference capital C (%)", labelpad=9)
        ax.margins(y=0.15)
        _legend(ax)
        _save(fig, output, "01_cumulative_net_pnl",
              "Source: buffer_FF5_unit/daily.csv and buffer_FF7_unit/daily.csv. Arithmetic sum of daily P&L/C; no NAV compounding.\n"
              "Net of stock trading and borrow costs; financing excluded. The shaded follow-up sample is not an untouched holdout.")

        fig, ax = _figure("Follow-up gross P&L, implementation costs and net P&L", primary_subtitle)
        _vertical_bars(ax, cost_values, ["Gross P&L", "Trading + borrow\ncost drag", "Net P&L"])
        _save(fig, output, "02_followup_cost_decomposition",
              "Source: summary.csv. Annual figures = 252 × mean daily P&L/C; costs are shown as negative drags.\n"
              "Fixed reference capital C; unit budgets are not redistributed across empty slots. Financing excluded.")

        fig, ax = _figure("Follow-up net P&L contributions by health care industry",
                          primary_subtitle, horizontal=True)
        y = np.arange(len(_GROUPS), dtype=float)
        height = 0.34
        for index, model in enumerate(_MODELS):
            bars = ax.barh(y + (index - 0.5) * height, industry_values[index], height,
                           color=_COLORS[model], label=_MODEL_LABELS[model], zorder=3)
            ax.bar_label(bars, labels=[f"{v:+.2f}%" if v != 0 else "0.00%" for v in industry_values[index]],
                         padding=4, fontsize=9)
        ax.set_yticks(y, list(_GROUPS.values()))
        ax.invert_yaxis()
        ax.axvline(0, color="#505050", linewidth=0.9, zorder=2)
        ax.xaxis.set_major_formatter(PercentFormatter(xmax=100))
        ax.set_xlabel("Annual net P&L contribution / fixed reference capital C (%)", labelpad=9)
        _bar_limits(ax, industry_values, horizontal=True)
        _legend(ax)
        _save(fig, output, "03_followup_industry_contributions",
              "Source: group_attribution_summary.csv. Static source industry labels; stock-level trading and borrow costs allocated to each group.\n"
              "Annual contributions = 252 × mean daily net P&L/C and sum to the primary strategy's annual net P&L. Financing excluded.")

        fig, ax = _figure("Follow-up net P&L under execution and cost stresses", primary_subtitle)
        _vertical_bars(ax, stress_values, list(_STRESSES.values()))
        _save(fig, output, "04_followup_stress_net_pnl",
              "Source: summary.csv. Annual figures = 252 × mean daily net P&L/C. Base execution: next close; delayed execution: second close.\n"
              "Hard borrow: 300 bp/year for biotechnology, 100 bp/year otherwise. The spread stress doubles half-spreads only. Financing excluded.")
