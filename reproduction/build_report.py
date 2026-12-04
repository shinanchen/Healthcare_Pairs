"""Build the English research PDF and Markdown from saved, frozen result tables.

This is a presentation step only. It neither changes the experiment nor runs
models, backtests, inference, source-data repairs, or parameter searches.
"""
from __future__ import annotations

from datetime import date
from html import escape
from pathlib import Path
import json
import re

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
    Image, KeepTogether,
)


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs"
RAW_RESULTS = ROOT / "results"
RESULTS = RAW_RESULTS / "calendar_corrected"
WIDTH = A4[0] - 88
NAVY = colors.HexColor("#183E59")
BLUE = colors.HexColor("#245F86")
GRAY = colors.HexColor("#53616C")
PALE = colors.HexColor("#EFF4F7")
ORANGE = colors.HexColor("#A34E11")


def pct(value, digits=2):
    return f"{float(value) * 100:.{digits}f}%"


def signed_pp(value, digits=2):
    return f"{float(value) * 100:+.{digits}f} pp"


def number(value, digits=3):
    return f"{float(value):.{digits}f}"


def row(frame, **conditions):
    mask = pd.Series(True, index=frame.index)
    for key, value in conditions.items():
        mask &= frame[key].eq(value)
    found = frame.loc[mask]
    if len(found) != 1:
        raise ValueError(f"Expected one saved row: {conditions}; found {len(found)}")
    return found.iloc[0]


def plain(text):
    text = re.sub(r"<b>(.*?)</b>", r"**\1**", text)
    text = re.sub(r"<i>(.*?)</i>", r"*\1*", text)
    text = text.replace("<br/>", "\n")
    text = re.sub(r'<link href="([^"]+)">([^<]+)</link>', r"[\2](\1)", text)
    text = re.sub(r"<[^>]*>", "", text)
    return text.replace("&gt;", ">").replace("&lt;", "<").replace("&amp;", "&")


def safe_html(text):
    """Escape literal ampersands without disturbing intentional inline markup."""
    return re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;)", "&amp;", text)


class Report:
    def __init__(self):
        fontdir = Path("/usr/share/fonts/truetype/dejavu")
        for name, path in [("DV", "DejaVuSans.ttf"), ("DV-Bold", "DejaVuSans-Bold.ttf"),
                           ("DV-Oblique", "DejaVuSans-Oblique.ttf"),
                           ("DV-Mono", "DejaVuSansMono.ttf")]:
            pdfmetrics.registerFont(TTFont(name, str(fontdir / path)))
        pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-Bold", italic="DV-Oblique", boldItalic="DV-Bold")
        self.styles = {
            "title": ParagraphStyle("title", fontName="DV-Bold", fontSize=23, leading=28,
                                    textColor=NAVY, spaceAfter=12),
            "section": ParagraphStyle("section", fontName="DV-Bold", fontSize=18, leading=23,
                                      textColor=NAVY, spaceAfter=12),
            "sub": ParagraphStyle("sub", fontName="DV-Bold", fontSize=10.5, leading=14,
                                  textColor=NAVY, spaceBefore=10, spaceAfter=5),
            "body": ParagraphStyle("body", fontName="DV", fontSize=9.2, leading=13,
                                   textColor=colors.HexColor("#202A32"), spaceAfter=8),
            "small": ParagraphStyle("small", fontName="DV", fontSize=7.8, leading=10.8,
                                    textColor=GRAY, spaceAfter=6),
            "table": ParagraphStyle("table", fontName="DV", fontSize=8.0, leading=10.5,
                                    textColor=colors.HexColor("#202A32")),
            "tablehead": ParagraphStyle("tablehead", fontName="DV-Bold", fontSize=8.0, leading=10.5,
                                        textColor=colors.white),
            "mono": ParagraphStyle("mono", fontName="DV-Mono", fontSize=7.6, leading=11,
                                   textColor=NAVY, spaceAfter=7),
            "callout": ParagraphStyle("callout", fontName="DV", fontSize=9.5, leading=13.6,
                                      textColor=NAVY, spaceAfter=0),
        }
        self.story = []
        self.markdown = []
        self.page_count = 1

    def title(self, text, subtitle):
        self.story += [Paragraph(escape(text), self.styles["title"]),
                       Paragraph(escape(subtitle), self.styles["small"]), Spacer(1, 6)]
        self.markdown += [f"# {text}", subtitle, ""]

    def section(self, title):
        if self.story:
            self.story.append(PageBreak())
            self.page_count += 1
        self.story.append(Paragraph(escape(title), self.styles["section"]))
        self.markdown += ["", f"## {title}", ""]

    def sub(self, text):
        self.story.append(Paragraph(escape(text), self.styles["sub"]))
        self.markdown += [f"### {text}", ""]

    def p(self, text, small=False):
        self.story.append(Paragraph(safe_html(text), self.styles["small" if small else "body"]))
        self.markdown += [plain(text), ""]

    def callout(self, text):
        box = Table([[Paragraph(safe_html(text), self.styles["callout"])]], colWidths=[WIDTH])
        box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), PALE),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CCD9E2")),
            ("LEFTPADDING", (0, 0), (-1, -1), 11),
            ("RIGHTPADDING", (0, 0), (-1, -1), 11),
            ("TOPPADDING", (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ]))
        self.story += [box, Spacer(1, 10)]
        self.markdown += ["> " + plain(text).replace("\n", "\n> "), ""]

    def table(self, headers, rows, widths=None, caption=None):
        widths = widths or [WIDTH / len(headers)] * len(headers)
        cells = [[Paragraph(escape(str(x)), self.styles["tablehead"]) for x in headers]]
        cells += [[Paragraph(escape(str(x)), self.styles["table"]) for x in r] for r in rows]
        table = Table(cells, colWidths=widths, repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
            ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.HexColor("#C8D3DC")),
        ]))
        self.story += [table, Spacer(1, 6)]
        self.markdown += ["| " + " | ".join(map(str, headers)) + " |",
                          "| " + " | ".join(["---"] * len(headers)) + " |"]
        self.markdown += ["| " + " | ".join(str(x).replace("|", "/").replace("\n", " ") for x in r) + " |" for r in rows]
        self.markdown.append("")
        if caption:
            self.p(caption, small=True)

    def figure(self, stem, caption):
        path = RESULTS / "figures" / f"{stem}.png"
        self.story += [Image(str(path), width=WIDTH, height=WIDTH * 2010 / 3540), Spacer(1, 4)]
        self.markdown += [f"![{caption}](../results/calendar_corrected/figures/{stem}.png)", ""]
        self.p(caption, small=True)

    def code(self, text):
        self.story.append(Paragraph(escape(text).replace("\n", "<br/>"), self.styles["mono"]))
        self.markdown += ["```text", text, "```", ""]

    def finish(self):
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "RESULTS_REPORT.md").write_text("\n".join(self.markdown), encoding="utf-8")

        def chrome(canvas, doc):
            canvas.saveState()
            canvas.setFont("DV", 7)
            canvas.setFillColor(GRAY)
            canvas.drawString(44, A4[1] - 27, "HAORAN / HEALTHCARE PAIRS EXTENSION")
            canvas.drawRightString(A4[0] - 44, A4[1] - 27, "RESEARCH REPORT / 03 DEC 2026")
            canvas.setStrokeColor(colors.HexColor("#CCD6DE"))
            canvas.setLineWidth(0.5)
            canvas.line(44, 35, A4[0] - 44, 35)
            canvas.drawString(44, 22, "Arithmetic P&L per fixed C | Source-data qualifications apply")
            canvas.drawRightString(A4[0] - 44, 22, str(doc.page))
            canvas.restoreState()

        doc = SimpleDocTemplate(str(OUT / "Extension_Report.pdf"), pagesize=A4,
                                leftMargin=44, rightMargin=44, topMargin=49, bottomMargin=47,
                                title="FF5 + 2 Healthcare Pairs Extension: Controlled Research Report",
                                author="Haoran - Healthcare Pairs Project",
                                subject="Matched factor comparison, frozen results, robustness and data limitations")
        doc.build(self.story, onFirstPage=chrome, onLaterPages=chrome)
        print(f"Wrote {OUT / 'Extension_Report.pdf'}")
        print(f"Wrote {OUT / 'RESULTS_REPORT.md'}")


def build():
    s = pd.read_csv(RESULTS / "summary.csv")
    pairs = pd.read_csv(RESULTS / "paired_comparisons.csv")
    funds = pd.read_csv(RESULTS / "funding_summary.csv")
    years = pd.read_csv(RESULTS / "yearly.csv")
    groups = pd.read_csv(RESULTS / "group_attribution_summary.csv")
    combined = pd.read_csv(RESULTS / "combined_tracking_summary.csv")
    freeze = json.loads((ROOT / "validation/pre_results_freeze.json").read_text())
    correction_freeze = json.loads((ROOT / "validation/calendar_repair_freeze.json").read_text())
    repair = json.loads((RESULTS / "repair_diagnostics.json").read_text())
    raw_s = pd.read_csv(RAW_RESULTS / "summary.csv")
    diag = json.loads((RESULTS / "models/factor_diagnostics.json").read_text())
    base = row(s, book="buffer_FF5_unit", period="followup")
    ext = row(s, book="buffer_FF7_unit", period="followup")
    inference = row(pairs, rule="buffer", sizing="unit", period="followup")
    risk = {m: row(s, book=f"buffer_{m}_risk63", period="followup") for m in ["FF5", "FF7"]}
    r = Report()

    # 1. Outcome and scope. The source problem is visible before performance.
    r.title("FF5 + 2 Healthcare Pairs Extension",
            "Calendar-corrected retrospective comparison | Haoran's research contribution | 3 December 2026")
    r.callout("<b>Finding: the corrected extension improves point estimates; superiority is not statistically established.</b> "
              "The controlled comparison uses a targeted, documented return-calendar repair after an audit of the "
              "initial frozen run. Both the original and corrected results are retained. This is retrospective "
              "research, with remaining source, classification and execution limitations; it is not a validated "
              "live trading record.")
    r.p(f"In the primary absolute-z rank-buffer strategy, the retrospective follow-up sample "
        f"(2 January 2019 to 30 September 2026; {int(base.n_days):,} sessions) produces annual net P&L/C of "
        f"<b>{pct(base.net_ret_pa, 4)} for FF5 and {pct(ext.net_ret_pa, 4)} for FF5 + 2</b>. "
        f"The corresponding net Sharpe ratios are {number(base.net_sharpe)} and {number(ext.net_sharpe)}. "
        "These are fixed-capital arithmetic research statistics, not compounded investor returns. [S4]")
    r.table(["Follow-up primary unit buffer", "FF5", "FF5 + 2"], [
        ["Annual gross P&L/C", pct(base.gross_ret_pa, 4), pct(ext.gross_ret_pa, 4)],
        ["Annual trading + borrow cost/C", pct(base.cost_plus_borrow_pa, 4), pct(ext.cost_plus_borrow_pa, 4)],
        ["Annual net P&L/C", pct(base.net_ret_pa, 4), pct(ext.net_ret_pa, 4)],
        ["Annual net P&L volatility", pct(base.net_vol_pa, 3), pct(ext.net_vol_pa, 3)],
        ["Net Sharpe (annual mean / volatility)", number(base.net_sharpe), number(ext.net_sharpe)],
        ["Annual one-way turnover / C", number(base.turnover_oneway_pa) + "x", number(ext.turnover_oneway_pa) + "x"],
    ], widths=[WIDTH * .54, WIDTH * .23, WIDTH * .23],
        caption="Source: results/calendar_corrected/summary.csv, buffer_FF5_unit and buffer_FF7_unit, followup. Net includes trading and borrow; financing is separate. [S4]")
    r.p(f"The extension's gross-P&L gap is {signed_pp(ext.gross_ret_pa - base.gross_ret_pa)} per year, "
        f"whereas its annual cost drag changes by only {signed_pp(ext.cost_plus_borrow_pa - base.cost_plus_borrow_pa)}. "
        "Thus the observed net improvement is mainly a gross-P&L result; the additional cost drag is much smaller. "
        "Similar turnover also gives no evidence that the additional factors reduce implementation burden. [S4]")
    r.p(f"The paired annual mean difference (FF5 + 2 minus FF5) is {signed_pp(inference.mean_diff_pa)}. "
        f"Its conditional 95% stationary-bootstrap interval is [{inference.mean_diff_ci95_low * 100:+.2f}, "
        f"{inference.mean_diff_ci95_high * 100:+.2f}] percentage points and contains zero. "
        "The study therefore does <b>not</b> establish statistically significant inferiority or superiority. "
        "The corrected findings support further research, with insufficient evidence for a definitive superiority "
        "claim or a deployment recommendation. [S5]")
    r.p("<b>Scope.</b> This deliverable reconstructs the November 12 trading semantics and implements a controlled "
        "factor extension in an isolated package. It does not reproduce an unavailable full-team final buffer run, "
        "certify all group deliverables, or modify the supplied original repository. The calendar correction "
        "was specified after the raw run but before corrected fitting or P&L, with no strategy parameter changes. "
        "The follow-up period had already "
        "been examined in earlier research; it is not an untouched holdout. [S1, S8]")
    r.p("Unless explicitly labeled original/raw, every performance table and figure in this report uses "
        "results/calendar_corrected/. The original comparison and the material direction reversal are shown in Section 7.", small=True)

    # 2. What changes and what is held fixed.
    r.section("1. Matched research design and factor construction")
    r.p("<b>Research question.</b> Do a healthcare-relative factor and a within-healthcare industry-relative factor "
        "improve pairs-overlay performance when both arms share stock observations, formation dates, eligibility, "
        "trading rules, execution timing, budgets and costs? The factor specification is the intended intervention. "
        "Different residuals may produce different selected pairs; holding the exact pair set fixed would answer a different question. [S1]")
    r.sub("Public portfolio proxies, fixed before this run")
    r.code("Healthcare factor = FF12 Hlth - (Mkt-RF + RF)\nIndustry factor = mapped FF49 industry - FF12 Hlth")
    r.table(["Supplied healthcare groups", "FF49 proxy", "Added industry factor"], [
        ["Pharmaceuticals; biotechnology", "Drugs", "FF49 Drugs - FF12 Hlth"],
        ["Medical technology; life science tools", "MedEq", "FF49 MedEq - FF12 Hlth"],
        ["Health care services; health care technology", "Hlth", "FF49 Hlth - FF12 Hlth"],
    ], widths=[WIDTH * .46, WIDTH * .15, WIDTH * .39])
    r.p("FF12 Hlth is the broad healthcare portfolio; FF49 Hlth is a distinct portfolio in the 49-industry system. "
        "The six supplied groups share three proxy buckets. These French industry portfolios are public proxies, "
        "not an exact historical reconstruction of six GICS portfolios. Packaged provenance records a 28 October 2026 "
        "retrieval and a 30 September 2026 endpoint. All internal daily-return inputs are decimals. [S2, S3]")
    r.sub("Estimation and information timing")
    r.p("Each stock's excess return is fitted by rolling OLS with an intercept over 252 calendar trading sessions, "
        "requiring at least 126 complete observations. All slopes are re-estimated in each arm. FF5 slopes shrink "
        "30% toward the eligible cross-sectional mean within that fitted model; the two extra slopes shrink 30% "
        "toward their fixed proxy-bucket means. Pool membership is known at the estimation date. The completed "
        "coefficients and targets are lagged one session before residual construction. [S1, S3]")
    r.code("Residual(i,t) = r(i,t) - RF(t) - beta(i,t-1)' factors(i,t)")
    r.p("The fitted intercept is deliberately retained in the residual rather than subtracted, matching the inherited "
        "research convention. The FF5 and FF5+2 fits use the same complete observation rows and publish the "
        "intersection of valid residual masks. The extension is not created by mechanically subtracting a common "
        "industry-return series from already-saved FF5 residuals. Ill-conditioned or singular fits would be rejected. [S1, S3]")
    r.sub("Matched observations and source restrictions")
    r.p(f"The return panel contains 756 security columns over 6,726 dates from 3 January 2000 to "
        f"30 September 2026. Both factor outputs retain {diag['mapped_stock_count']} mapped securities and "
        f"{diag['matched_valid_cells']:,} valid residual cells; masks are identical and no singular fit is reported. "
        "Twenty-five unmapped return identifiers, including retired securities, are excluded from both arms. "
        "Equal exclusions improve comparability but do not remove survivorship or classification bias. [S2, S3, S8]")
    r.p("The source eligibility panel has no eligible stock before 31 December 2001. Consequently the preceding "
        "499 sessions have empty shrinkage pools; available fitted slopes remain unshrunk. No later member is "
        "inserted into an earlier pool. Formation uses the latest recorded month-end snapshot on or before the "
        "formation trading close, which can conservatively select the previous month. [S1, S8]")

    # 3. Mechanically specific methods.
    r.section("2. Formation, execution and fixed-capital accounting")
    r.sub("Pair formation and trading signals")
    r.table(["Component", "Frozen specification"], [
        ["Formation schedule", "Last June/December trading closes; 50 windows, from 31 Dec 2001 through 30 Jun 2026."],
        ["Candidate spread", "Within the same supplied industry group; 252 cumulative-residual sessions; at least 200 valid residual observations per stock."],
        ["Statistical filters", "Dickey-Fuller-with-intercept t < -2.86; estimated half-life between 5 and 63 sessions; fixed formation mean and sample SD."],
        ["Economic hurdle", "1.5 spread SD >= 2 x 56 bp reference round-trip cost; kept fixed under all execution-cost stresses."],
        ["Selection and caps", "Rank by DF t; at most 20 pairs, two appearances per stock and eight pairs per industry group."],
        ["Primary buffer", "Ten fixed slots. Enter among the ten largest absolute z scores, against spread sign; exit when oriented doubled rank exceeds 20."],
        ["Secondary threshold", "Twenty fixed slots. Enter at 2 <= abs(z) < 4; convergence/crossing exit at abs(z) <= 0.5 or sign crossing; stop at abs(z) >= 4; time limit max(10, ceil(2 x half-life))."],
    ], widths=[WIDTH * .25, WIDTH * .75], caption="The primary buffer has no ordinary zero-crossing, stop-loss or half-life time exit. Source: frozen protocol/configuration and backtest implementation. [S1, S8]")
    r.p("Ordinary decisions occur at the final trading close of each week. A decision at close d executes at "
        "close d+1 and first earns close-to-close P&L on d+2. The delay stress executes at d+2. Five consecutive "
        "unavailable residual sessions trigger a forced-exit decision, including between weekly decisions, with "
        "the same execution delay. Predetermined six-month endpoints and the final evaluation endpoint liquidate "
        "positions at the closing mark and incur costs. [S1, S8]")
    r.sub("Exposure and costs are charged to actual stock positions")
    r.p("An active pair receives 1/slots long and 1/slots short per fixed reference capital C. All ten buffer slots "
        "occupied therefore target one unit long plus one unit short before stock netting. Empty budgets are not "
        "redistributed. Holdings drift with returns between orders; overlapping stock legs are netted before "
        "transaction costs, borrow and exposure are calculated. One-way turnover is half the sum of absolute "
        "net stock orders divided by C. [S1, S8]")
    r.table(["Snapshot size", "Half-spread", "Impact", "Base cost / net stock order"], [
        ["Market cap >= USD 10bn", "5 bp", "9 bp", "14 bp"],
        ["Other / missing size", "10 bp", "19 bp", "29 bp"],
    ], widths=[WIDTH * .40, WIDTH * .17, WIDTH * .15, WIDTH * .28])
    r.p("Borrow costs are 30 bp per year on preceding-close short market value using actual calendar days/365. "
        "These are specified cost floors, not complete historical measured spreads. The fixed formation hurdle "
        "does not rise with the higher small/mid-cap execution cost. After the targeted calendar correction, "
        "any remaining missing stock return is excluded from model fitting; cumulative signals treat missing "
        "residual increments as zero, and the ledger marks held missing stock returns at zero until an exit. "
        "The repair and remaining limitations are documented in Sections 7 and 8. [S1, S8, S10]")
    r.p("<b>Reporting convention.</b> Daily P&L is divided by fixed C; annual means are 252 times daily mean, "
        "volatility is daily sample SD times sqrt(252), and the reported Sharpe is annual mean divided by that "
        "volatility. Cumulative P&L is an arithmetic sum. A value below -100% of C is possible in this fixed-notional "
        "research ledger and is not a simulated limited-liability investor NAV. [S4, S8]", small=True)

    # 4. Main evidence, separated periods, conditional uncertainty.
    r.section("3. Primary results and conditional inference")
    r.table(["Primary unit buffer", "FF5 annual net", "FF5+2 annual net", "Net Sharpe: FF5 / FF5+2"], [
        ["Development: 2002-2018", pct(row(s, book="buffer_FF5_unit", period="development").net_ret_pa, 3),
         pct(row(s, book="buffer_FF7_unit", period="development").net_ret_pa, 3),
         number(row(s, book="buffer_FF5_unit", period="development").net_sharpe) + " / " + number(row(s, book="buffer_FF7_unit", period="development").net_sharpe)],
        ["Follow-up: 2019-Sep 2026", pct(base.net_ret_pa, 3), pct(ext.net_ret_pa, 3),
         number(base.net_sharpe) + " / " + number(ext.net_sharpe)],
    ], widths=[WIDTH * .31, WIDTH * .21, WIDTH * .21, WIDTH * .27],
        caption="Development: 4,279 sessions; follow-up: 1,947 sessions. Calendar-corrected retrospective results; periods are not pooled for inference. [S4]")
    r.figure("01_cumulative_net_pnl", "Figure 1. Net P&L is summed without compounding. The shaded sample is an observed retrospective follow-up, not a pristine test. All curves inherit the source-return qualifications. [S4, S10]")
    r.p("Both arms lose money in development after specified costs, with a smaller loss for FF5+2. Both become "
        "positive in follow-up, when the extension's point estimate is higher. The change between periods and the large cumulative path swings "
        "argue against treating one period's mean as a stable expected payoff. The primary follow-up net-P&L "
        f"drawdowns are {pct(base.net_max_drawdown, 2)} of C for FF5 and {pct(ext.net_max_drawdown, 2)} for FF5+2; "
        "these are drawdowns in arithmetic cumulative P&L, not compounded wealth. [S4]")
    r.table(["Paired follow-up estimate", "FF5+2 minus FF5", "95% interval"], [
        ["Annual net mean difference", signed_pp(inference.mean_diff_pa),
         f"[{inference.mean_diff_ci95_low * 100:+.2f}, {inference.mean_diff_ci95_high * 100:+.2f}] pp"],
        ["Net Sharpe difference", number(inference.sharpe_diff),
         f"[{inference.sharpe_diff_ci95_low:+.3f}, {inference.sharpe_diff_ci95_high:+.3f}]"],
    ], widths=[WIDTH * .43, WIDTH * .27, WIDTH * .30])
    r.p("Inference uses 10,000 paired circular stationary-bootstrap draws, mean block length 21 sessions, "
        "seed 20261203, and uncentered percentile intervals. The paired Newey-West mean-difference t statistic "
        f"is {inference.nw_mean_diff_t:.3f} with {int(inference.nw_lags)} lags. Intervals are conditional on this fixed "
        "specification; they do not correct for prior research, omitted source returns or classification bias. "
        "The group's full historical trial count is unavailable, so no definitive deflated-Sharpe result is claimed. [S5, S8]")

    # 5. Secondary designs: no post-result strategy selection.
    r.section("4. Secondary sizing, funding and threshold control")
    r.sub("A causal sizing target is not a realized risk guarantee")
    r.p("The secondary buffer comparison estimates gross unit-book volatility over the previous 63 sessions, "
        "lags the estimate one day, and sets scale = min(1, 3.5% / estimated volatility). Inadequate history or "
        "zero estimated volatility gives zero allocation. The scale changes actual decision-date positions; "
        "trading costs and borrow are recalculated from the resulting trades. This is not ex-post multiplication "
        "of a completed P&L series. [S1, S8]")
    r.table(["Follow-up 63-session sizing", "FF5", "FF5 + 2"], [
        ["Annual net P&L/C", pct(risk['FF5'].net_ret_pa, 4), pct(risk['FF7'].net_ret_pa, 4)],
        ["Realized annual net volatility", pct(risk['FF5'].net_vol_pa, 3), pct(risk['FF7'].net_vol_pa, 3)],
        ["Net Sharpe", number(risk['FF5'].net_sharpe), number(risk['FF7'].net_sharpe)],
        ["Annual one-way turnover/C", number(risk['FF5'].turnover_oneway_pa) + 'x', number(risk['FF7'].turnover_oneway_pa) + 'x'],
        ["Annual net after conditional funding", pct(row(funds, book='buffer_FF5_risk63', period='followup').funded_net_pa, 4),
         pct(row(funds, book='buffer_FF7_risk63', period='followup').funded_net_pa, 4)],
    ], widths=[WIDTH * .54, WIDTH * .23, WIDTH * .23], caption="Calendar-corrected secondary results. Realized volatility need not equal the 3.5% signal target. [S4, S6]")
    rp = row(pairs, rule="buffer", sizing="risk63", period="followup")
    r.p(f"The risk-sized paired annual net difference is {signed_pp(rp.mean_diff_pa)}, with a 95% interval of "
        f"[{rp.mean_diff_ci95_low * 100:+.2f}, {rp.mean_diff_ci95_high * 100:+.2f}] pp. This interval also includes zero. "
        "The target controls an estimated overlay gross-P&L risk measure; subsequent returns, weekly adjustments, "
        "costs and drift affect realized net volatility. It does not guarantee 3.5% total portfolio tracking error. [S5]")
    r.sub("Funding is a transparent conditional sensitivity")
    r.p("Primary net already deducts stock borrow, but excludes a separate financing layer. The funding sensitivity "
        "charges the preceding known GC repo rate plus 100 bp on prior marked long notional and credits repo "
        "minus 50 bp on prior marked short notional, using actual days/365. The source annual percentage rate "
        "is converted to a decimal before accrual. These are assumed marked-notional terms, not observed broker "
        "quotes or a full loan-principal cash ledger. [S1, S6, S8]")
    r.p(f"For the primary unit books, adding this layer changes follow-up annual net P&L/C to "
        f"{pct(row(funds, book='buffer_FF5_unit', period='followup').funded_net_pa, 3)} for FF5 and "
        f"{pct(row(funds, book='buffer_FF7_unit', period='followup').funded_net_pa, 3)} for FF5+2. "
        "Funding therefore matters to absolute feasibility even when the paired factor comparison is little changed. [S6]")
    r.sub("The predeclared threshold rule points in the same direction")
    r.table(["Twenty-slot threshold control", "FF5 annual net", "FF5+2 annual net", "Net Sharpe: FF5 / FF5+2"], [
        [period.title(), pct(row(s, book='threshold_FF5_unit', period=period).net_ret_pa, 3),
         pct(row(s, book='threshold_FF7_unit', period=period).net_ret_pa, 3),
         number(row(s, book='threshold_FF5_unit', period=period).net_sharpe) + " / " + number(row(s, book='threshold_FF7_unit', period=period).net_sharpe)]
        for period in ['development', 'followup']
    ], widths=[WIDTH * .31, WIDTH * .21, WIDTH * .21, WIDTH * .27])
    r.p("Both threshold arms have positive follow-up net P&L after specified costs, with a higher point estimate "
        "for FF5+2. The extension also loses less in development. This predeclared secondary result supports "
        "the direction of the buffer comparison, but it uses the same sample and is not an independent "
        "replication. It does not replace the primary rule after inspection. [S1, S4]")

    # 6. All predeclared stress conditions.
    r.section("5. Predeclared execution and cost stresses")
    scenarios = [('unit', 'Base case'), ('delay_two_closes', '+1 close execution delay'),
                 ('double_half_spread', 'Double half-spread'), ('hard_borrow', 'Borrow 300 / 100 bp'),
                 ('combined', 'All three stresses')]
    r.table(["Follow-up unit-buffer scenario", "FF5 annual net", "FF5+2 annual net"], [
        [label, pct(row(s, book=f'buffer_FF5_{key}', period='followup').net_ret_pa, 3),
         pct(row(s, book=f'buffer_FF7_{key}', period='followup').net_ret_pa, 3)]
        for key, label in scenarios
    ], widths=[WIDTH * .50, WIDTH * .25, WIDTH * .25])
    r.figure("04_followup_stress_net_pnl", "Figure 2. All predeclared stresses use the same unit-budget buffer design and corrected return sample. These are source-conditional scenario results, not worst-case loss estimates. [S1, S4, S10]")
    r.p("The delay moves execution from the next close to the second close. The spread stress doubles the "
        "half-spread only, leaving impact unchanged: large-cap costs become 19 bp and other costs 39 bp per net "
        "stock order. The borrow stress is 300 bp annually for biotechnology shorts and 100 bp for other shorts. "
        "The combined scenario applies all three. Factor mapping, statistical formation filters and the baseline "
        "formation-cost hurdle remain fixed; cost repricing is not an opportunity to select a new strategy. [S1]")
    r.p("Both models retain positive net P&L under every listed follow-up stress, and FF5+2 has the higher "
        "point estimate in each. Extra delay slightly improves FF5 but worsens FF5+2, illustrating that a "
        "delay is a path-dependent perturbation rather than a monotone fee. This does not justify choosing the "
        "more favorable delay retrospectively. The combined stress lowers FF5+2 from about 8.10% to 4.83% "
        "annual net P&L/C before the separate financing layer. Stress robustness is encouraging within the "
        "specified scenarios, but is not an uncertainty interval or a guarantee of live profitability. [S4, S10]")

    # 7. Group and annual concentration rather than average-only interpretation.
    r.section("6. Industry and calendar concentration")
    r.figure("03_followup_industry_contributions", "Figure 3. Net industry contributions sum to strategy net P&L/C. Static source group labels are used; stock-level trading and borrow costs are allocated to each industry. [S7]")
    r.p("FF5+2's positive net P&L is concentrated in biotechnology, with positive pharmaceuticals and medical-technology contributions. Its "
        f"biotechnology contribution is {signed_pp(row(groups, model='FF7', period='followup', group='biotech').net_pa)}/year, "
        f"medical technology contributes {signed_pp(row(groups, model='FF7', period='followup', group='medtech').net_pa)}, "
        f"and tools {signed_pp(row(groups, model='FF7', period='followup', group='tools').net_pa)}; "
        f"services contribute {signed_pp(row(groups, model='FF7', period='followup', group='services').net_pa)} versus "
        f"FF5's {signed_pp(row(groups, model='FF5', period='followup', group='services').net_pa)}. Tools remain a detractor "
        "and the source health-care-technology group contributes zero in both arms. Contributions describe realized strategy exposures and outcomes; they "
        "are not causal estimates of sector-level skill. [S7]")
    yearrows = []
    for year in range(2019, 2027):
        a = row(years, book='buffer_FF5_unit', year=year)
        b = row(years, book='buffer_FF7_unit', year=year)
        yearrows.append([str(year) + (' through Sep' if year == 2026 else ''), int(a.n_days),
                         pct(a.net_ret_pa, 2), pct(b.net_ret_pa, 2)])
    r.table(["Calendar segment", "Sessions", "FF5 annualized net", "FF5+2 annualized net"], yearrows,
            widths=[WIDTH * .31, WIDTH * .14, WIDTH * .275, WIDTH * .275],
            caption="Annualized arithmetic means, not compounded yearly returns. The 2026 row covers 187 sessions through 30 September and is not a full-year forecast. [S7]")
    r.p("Relative performance is uneven: FF5+2 wins in 2020, 2021, 2024 and partial 2026, but trails in 2019, "
        "2022, 2023 and 2025. Selecting favorable years after inspection would overstate reliability. The "
        "calendar correction is included; the remaining source qualifications still apply. [S7, S10]")

    # 8. Preserve the original result and explicitly describe the later repair.
    r.section("7. Audited calendar correction and preserved raw run")
    r.callout("<b>The corrected result is the lead research result.</b> The original raw-input experiment remains "
              "available as an audit record. A demonstrable upstream calendar defect was repaired under a "
              "separate amendment frozen before corrected fitting or P&L. No strategy parameter, date window, "
              "factor map, universe rule or outcome filter was changed. [S10]")
    r.p("The inherited builder computes adjacent price changes on a union calendar before filtering to the "
        "trading calendar. Inserted non-session rows can therefore leave the next genuine session's return "
        "missing. In the original packaged panel all 756 stock returns are absent on 8 September 2026; only "
        "17 are observed on 28 November 2025, four on 22 June 2026 and three on 6 July 2026. Both unit books "
        "were entirely zero-marked on 28 November 2025 and 8 September 2026 in the original run. These are "
        "original-data findings, not assertions about the corrected run. [S10]")
    r.sub("Correction specified before viewing its outcome")
    r.p("The original source Yahoo dividend/split-adjusted close panel was found locally. For IDs selected "
        "by the inherited active-and-Yahoo-present source rule, a replacement is permitted only when the raw "
        "return is missing, the native predecessor is an inserted non-FF5 session between adjacent FF5 sessions, "
        "and both adjacent session adjusted closes are finite and positive. The ratio is formed after aligning "
        "prices to actual FF5 sessions. Original observed returns are preserved. No price is filled, no "
        "future-availability condition is used and no return-size cutoff is imposed. [S10]")
    r.code("Repaired total return(t) = adjusted close(t) / adjusted close(previous FF5 session) - 1")
    r.p(f"The amendment frozen at {correction_freeze['frozen_utc'][:19].replace('T', ' ')} UTC repairs "
        f"{repair['repaired_cells']:,} missing cells across {repair['repaired_sessions']} sessions: "
        f"{repair['development']['repaired_cells']:,} cells / {repair['development']['repaired_sessions']} development sessions "
        f"and {repair['followup']['repaired_cells']:,} cells / {repair['followup']['repaired_sessions']} follow-up sessions. "
        f"It changes {repair['observed_cells_changed']} previously observed returns. Both factor fits and the full "
        "14-book matrix are rerun with the same original settings and evaluation procedures. This is a "
        "source correction after prior results were seen, not a new holdout or a price-only return proxy. [S10]")
    r.table(["Follow-up primary unit buffer", "FF5 annual net", "FF5+2 annual net"], [
        ["Original raw-input run", pct(row(raw_s, book='buffer_FF5_unit', period='followup').net_ret_pa, 4),
         pct(row(raw_s, book='buffer_FF7_unit', period='followup').net_ret_pa, 4)],
        ["Calendar-corrected run", pct(base.net_ret_pa, 4), pct(ext.net_ret_pa, 4)],
    ], widths=[WIDTH * .50, WIDTH * .25, WIDTH * .25],
        caption="Original: results/summary.csv. Corrected: results/calendar_corrected/summary.csv. Original tables are retained; the lead run was designated before viewing corrected outcomes. [S4, S10]")
    r.table(["Follow-up unit buffer", "Stale sessions", "Stale stock-days", "Share of held exposure-days"], [
        ["Original FF5", "80", "632", "1.9044%"],
        ["Original FF5+2", "67", "615", "1.8150%"],
        ["Corrected FF5", "23", "23", "0.08026%"],
        ["Corrected FF5+2", "41", "41", "0.12899%"],
    ], widths=[WIDTH * .34, WIDTH * .20, WIDTH * .20, WIDTH * .26],
        caption="Source audit on 1,947 follow-up sessions. Corrected books have zero wholly stale held-book sessions. The comparison reverses from -5.58 pp to +5.03 pp/year for FF5+2 minus FF5: the repair is economically consequential, not cosmetic. [S10]")

    # 9. Remaining qualifications and implementation assurance.
    r.section("8. Remaining limitations and implementation assurance")
    r.sub("A targeted correction does not validate the entire upstream dataset")
    r.p("The amendment repairs identified calendar-induced holes only. Other missing data remain, including "
        "periods outside a security's observed life. Large adjusted-close ratios are not winsorized; source "
        "prices and corporate actions are not independently certified. The monthly eligibility panel is kept "
        "as supplied, so the return repair does not rebuild every upstream eligibility calculation. Missing "
        "held returns still receive a zero mark pending the missing-data exit rule; a simulated exit does "
        "not establish that an illiquid or delisted stock could be closed at that mark. [S1, S10]")
    r.p("The security master is largely a current classification snapshot rather than point-in-time membership. "
        "The common exclusion of 25 unmapped identifiers, including retired names, may bias the universe. "
        "French industry portfolios imperfectly represent the six groups. Cost floors, uniform base borrow, "
        "lack of complete historical spread coverage and hypothetical financing terms do not establish live "
        "execution feasibility. Prior observation of the follow-up and an incomplete search history limit "
        "inferential interpretation. [S1-S3, S8]")
    r.sub("What has been completed and checked")
    r.p("The package contains matched residuals, 50 formation windows per arm, executed daily ledgers, stock "
        "holdings and orders, candidate/selected pairs, event logs, paired inference and the predeclared "
        "robustness tables. The recorded initial validation run reports 30 passing tests. Checks cover the "
        "November 12 worked-example pair/signal semantics, information timing, drift, overlap netting, empty "
        "slots, weekend borrow, charged liquidation, missing exits, factor units/shrinkage and paired inference. "
        "A cross-component review found no blocking causal or accounting defect in its examined path. These "
        "checks validate implementation behavior rather than investment performance. Five additional focused "
        "repair tests passed before the amendment freeze. An independent corrected-run review reconciles "
        "all 14 daily ledgers, 28 sample summaries, six funding layers and industry attribution, and checks "
        "the correction against source prices and hashes. [S8, S10]")
    r.p("Configuration, protocol, inputs, factor code and backtest code were hashed before the original run's "
        "real residual estimation or new performance calculation. The local freeze explicitly records that "
        "historical results were already known. Final-run code provenance and the later source-correction "
        "amendment are separate from that freeze. The original repository is unchanged; all new source "
        "transformations and outputs belong to the isolated extension. [S8, S10]")
    r.p("The original repaired cache remains excluded because its isolated-gap identification consulted "
        "following-day availability. This amendment instead reconstructs the return from two actual "
        "session-end adjusted prices already available by the current close. It is explicitly documented "
        "after the original experiment; that transparency does not turn the retrospective sample into "
        "an untouched evaluation period. [S1, S10]")
    r.sub("Reproducibility record")
    r.p("The primary freeze is validation/pre_results_freeze.json. The calendar amendment is "
        "validation/calendar_repair_freeze.json; its source manifest is inputs/calendar_repair_manifest.json. "
        "The corrected return panel, cell-level flags and per-date repair counts are saved alongside the "
        "corrected model/strategy outputs. Reproduction should use the preserved inputs and these recorded "
        "transformations rather than silently substituting a later downloaded data vintage. [S8, S10]")
    r.p("<b>Configuration SHA-256</b><br/>" + freeze['sha256']['config.json'] +
        "<br/><b>Original input manifest SHA-256</b><br/>" + freeze['sha256']['inputs/manifest.json'] +
        "<br/><b>Corrected returns SHA-256</b><br/>" + correction_freeze['sha256']['results/calendar_corrected/returns_repaired.parquet'], small=True)
    r.p('French source links (as recorded in supplied provenance): '
        '<link href="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_5_Factors_2x3_daily_CSV.zip">FF5 daily archive</link>; '
        '<link href="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/12_Industry_Portfolios_daily_CSV.zip">12-industry daily archive</link>; '
        '<link href="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/49_Industry_Portfolios_daily_CSV.zip">49-industry daily archive</link>. [S2]', small=True)

    # Appendix: deliberately separate from the adoption evidence.
    r.section("Appendix. Supplied-series risk diagnostic and sources")
    r.callout("<b>The following tracking-error values are descriptive diagnostics of the supplied series only.</b> "
              "They are not validated tradable tracking error, evidence of a true minimum portfolio risk, or "
              "a basis for adopting either factor specification.")
    r.table(["Overlapping supplied series: 1,946 days", "FF5 risk-sized", "FF5+2 risk-sized"], [
        ["Futures-minus-index annual volatility", pct(row(combined, book='buffer_FF5_risk63').benchmark_only_te_pa, 3),
         pct(row(combined, book='buffer_FF7_risk63').benchmark_only_te_pa, 3)],
        ["Supplied series plus overlay annual volatility", pct(row(combined, book='buffer_FF5_risk63').combined_te_pa, 3),
         pct(row(combined, book='buffer_FF7_risk63').combined_te_pa, 3)],
    ], widths=[WIDTH * .54, WIDTH * .23, WIDTH * .23], caption="The overlay is added to the supplied collateralized futures total return minus MSCI World Health Care net return, on common dates. No full-NAV cash accrual is added again. [S9]")
    r.p("The source futures series contains timing and calendar concerns: the 20 March 2020 expiry settlement "
        "does not represent an ordinary daily close, a missing 18 September 2020 observation creates a "
        "21 September interval mismatch, and the June 2026 expiry convention is not adjusted for the holiday. "
        "Their effects must be resolved using a verified contract calendar and matched valuation intervals "
        "before economic TE claims are made. The reported approximately "
        f"{pct(row(combined, book='buffer_FF5_risk63').benchmark_only_te_pa, 2)} baseline and "
        f"{pct(row(combined, book='buffer_FF5_risk63').combined_te_pa, 2)}/"
        f"{pct(row(combined, book='buffer_FF7_risk63').combined_te_pa, 2)} combined diagnostics "
        "therefore do not establish that a 3.5% mandate is inherently infeasible. [S9, S10]")
    r.sub("Decision and defensible next step")
    r.p("<b>The corrected extension is a promising research result, but deployment is premature.</b> Primary "
        "point estimates, risk-sized results, the threshold control and specified stresses favor FF5+2. "
        "However, the paired confidence intervals include zero, both models lose money in development, "
        "and the source repair materially reverses the original comparison. Neither model is established "
        "as ready to trade. A defensible next stage validates remaining source/corporate-action issues, "
        "historical membership and execution/borrow assumptions, then evaluates a newly frozen specification "
        "on subsequent unexamined observations. Preserve both runs and avoid tuning proxies or thresholds "
        "to strengthen the favorable point estimate.")
    r.sub("Source index and audit trail")
    refs = [
        ("S1", "config.json; docs/EXPERIMENT_PROTOCOL.md. Original frozen specification."),
        ("S2", "inputs/manifest.json, calendar_repair_manifest.json, us_ff5.prov.json, us_ind12.prov.json, us_ind49.prov.json. Source hashes and French metadata."),
        ("S3", "Corrected models/factor_diagnostics.json and models/residual_provenance.json. Factor diagnostics and hashes."),
        ("S4", "Corrected summary.csv; buffer_{FF5,FF7}_unit/daily.csv and formations.csv. Strategy performance."),
        ("S5", "Corrected paired_comparisons.csv. Paired inference."),
        ("S6", "Corrected funding_summary.csv and book-level funding_sensitivity.csv. Conditional financing."),
        ("S7", "Corrected group_attribution_summary.csv and yearly.csv. Concentration."),
        ("S8", "validation/pre_results_freeze.json, tests_initial.txt, independent_review.md, integration_review.md; results/run_provenance.json; reproduction/nov12_reference/."),
        ("S9", "Corrected combined_tracking_summary.csv and book-level combined_tracking.csv; inputs/futures.parquet, benchmarks.parquet; validation/integration_review.md."),
        ("S10", "docs/DATA_QUALITY.md; validation/calendar_repair_freeze.json, calendar_repair_review.md, tests_data_repair.txt; corrected repair_diagnostics.json, repair_flags.parquet, repair_by_date.csv."),
    ]
    for key, value in refs:
        r.p(f"<b>[{key}]</b> {escape(value)}", small=True)
    r.p("'Corrected' paths above are under results/calendar_corrected/. Other source paths are relative to "
        "the extension package unless expressly described as inherited. "
        "The report reads saved result tables; it performs no strategy search or backtest rerun. Full values "
        "and machine-readable audit records accompany the formatted report.", small=True)
    r.finish()


if __name__ == "__main__":
    build()
