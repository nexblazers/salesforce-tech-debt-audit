#!/usr/bin/env python3
"""Build the Salesforce Technical Debt Audit PDF.

Usage:  python3 build_report.py debt-audit
Reads:  <dir>/findings.csv, <dir>/summary.json
Writes: <dir>/Salesforce-Tech-Debt-Report.pdf
Needs:  pip install reportlab matplotlib
"""
import csv, json, os, sys, datetime
from collections import Counter, defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer,
                                Table, TableStyle, Image, PageBreak, KeepTogether)

POINTS = {"H": 5, "M": 2, "L": 0.5}
SEV_NAME = {"H": "High", "M": "Medium", "L": "Low"}
SEV_COLOR = {"H": "#C0392B", "M": "#E67E22", "L": "#7F8C8D"}
CATEGORIES = ["Fields", "Automation", "Code", "Reports & UI", "Security", "Storage"]
BRAND = "NexBlazers"
BRAND_URL = "nexblazers.com"
LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "nexblazers-logo.png")
HAS_LOGO = os.path.exists(LOGO)
NAVY = colors.HexColor("#1B2A41")
ACCENT = colors.HexColor("#0B6CB5")
LIGHT = colors.HexColor("#EEF3F8")

DISCLAIMER = [
    ("AI-generated content",
     "This report was produced by an AI assistant following the NexBlazers playbook, using data read from the Salesforce "
     "org named on the cover. AI systems can misread data, miss components or draw wrong conclusions. Every finding, "
     "score, summary and recommendation must be checked by a qualified Salesforce professional before any action is taken."),
    ("Information only, not professional advice",
     "This report is provided for general information. It is not consulting, legal, security, compliance or financial "
     "advice, and does not replace a review by a certified Salesforce professional who knows your business."),
    ("No warranty",
     "The playbook, scripts and this report are provided \"as is\" and \"as available\", without warranties of any kind, "
     "express or implied, including accuracy, completeness, fitness for a particular purpose and non-infringement."),
    ("Limitation of liability",
     "To the maximum extent permitted by applicable law, NexBlazers, its authors and contributors are not liable for any "
     "direct, indirect, incidental or consequential loss or damage, including data loss, downtime, failed deployments, "
     "business interruption or lost revenue, arising from use of or reliance on this report, the playbook or the scripts."),
    ("Your responsibility for changes",
     "The audit is read-only, but any change you make based on this report is your decision and your responsibility. "
     "Items marked as deletion candidates are not confirmed as unused: integrations, reports, formulas, dynamic code and "
     "external systems may depend on them. Permission sets, permission set groups, queues and public groups may also be "
     "used through folder sharing, manual sharing, Omni-Channel routing or tools outside Salesforce that the audit cannot "
     "see. Back up metadata and data, test in a sandbox and follow your change-management process before changing production."),
    ("Data privacy and confidentiality",
     "Running the audit sends org metadata, code and record counts to the AI provider chosen by the person running it. "
     "That person and their organisation are responsible for having authority to access the org and for complying with "
     "their company policies, contracts and data-protection laws that apply to them (for example India's Digital Personal "
     "Data Protection Act 2023 or the EU GDPR). NexBlazers does not receive, store or process any of this data. This report "
     "may contain confidential information about your systems; share it only with authorised people."),
    ("Trademarks and affiliation",
     "Salesforce, Apex, Flow, Lightning, AppExchange and related marks are trademarks of Salesforce, Inc. NexBlazers is "
     "independent and is not affiliated with, sponsored by or endorsed by Salesforce, Inc. Other names may be trademarks "
     "of their respective owners."),
    ("Licence",
     "The playbook and scripts are open source under the licence in the NexBlazers repository. This disclaimer forms "
     "part of the terms of use."),
]


def rating(idx):
    if idx <= 15: return "Healthy", "#27AE60"
    if idx <= 35: return "Moderate", "#F1C40F"
    if idx <= 60: return "High", "#E67E22"
    return "Critical", "#C0392B"


def load(d):
    with open(os.path.join(d, "findings.csv"), newline="", encoding="utf-8") as f:
        findings = list(csv.DictReader(f))
    with open(os.path.join(d, "summary.json"), encoding="utf-8") as f:
        summary = json.load(f)
    return findings, summary


def compute(findings, s):
    t = s.get("totals", {})
    total_pts = sum(POINTS.get(r["severity"], 0) for r in findings)
    denom = max(1, t.get("custom_fields", 0) + t.get("apex_classes", 0) + t.get("flows", 0))
    idx = min(100, round(total_pts / denom * 100))
    by_sev = Counter(r["severity"] for r in findings)
    by_cat = defaultdict(float)
    by_obj = defaultdict(lambda: [0.0, Counter()])
    by_rule = Counter(r["rule_id"] for r in findings)
    for r in findings:
        p = POINTS.get(r["severity"], 0)
        by_cat[r["category"]] += p
        if r.get("object"):
            by_obj[r["object"]][0] += p
            by_obj[r["object"]][1][r["severity"]] += 1
    return dict(points=total_pts, denom=denom, index=idx, by_sev=by_sev, by_cat=by_cat,
                by_obj=by_obj, by_rule=by_rule)


# ---------- charts ----------
def chart_severity(by_sev, path):
    labels = [SEV_NAME[k] for k in "HML" if by_sev.get(k)]
    vals = [by_sev[k] for k in "HML" if by_sev.get(k)]
    cols = [SEV_COLOR[k] for k in "HML" if by_sev.get(k)]
    fig, ax = plt.subplots(figsize=(3.2, 3.2), dpi=150)
    if vals:
        ax.pie(vals, labels=[f"{l}\n{v}" for l, v in zip(labels, vals)], colors=cols,
               startangle=90, wedgeprops=dict(width=0.38, edgecolor="white"),
               textprops=dict(fontsize=9))
    ax.set_title("Findings by severity", fontsize=10)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


def chart_categories(by_cat, path):
    cats = [c for c in CATEGORIES if by_cat.get(c)] + [c for c in by_cat if c not in CATEGORIES]
    vals = [by_cat[c] for c in cats]
    fig, ax = plt.subplots(figsize=(4.2, 3.2), dpi=150)
    ax.barh(cats[::-1], vals[::-1], color="#0B6CB5")
    for i, v in enumerate(vals[::-1]):
        ax.text(v, i, f" {v:g}", va="center", fontsize=8)
    ax.set_title("Debt points by category", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=8)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


def chart_api(api_versions, current, path):
    if not api_versions:
        return False
    items = sorted(((float(k), v) for k, v in api_versions.items()))
    xs = [f"{k:g}" for k, _ in items]
    cols = []
    for k, _ in items:
        if current and k < current - 15: cols.append(SEV_COLOR["H"])
        elif current and k < current - 9: cols.append(SEV_COLOR["M"])
        else: cols.append("#27AE60")
    fig, ax = plt.subplots(figsize=(7, 2.6), dpi=150)
    ax.bar(xs, [v for _, v in items], color=cols)
    ax.set_title("Code components by API version (red = 5+ yrs old, orange = 3-5 yrs)", fontsize=9)
    ax.tick_params(labelsize=7); plt.setp(ax.get_xticklabels(), rotation=60)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)
    return True


def chart_trend(history, path):
    if not history or len(history) < 2:
        return False
    fig, ax = plt.subplots(figsize=(7, 2.2), dpi=150)
    ax.plot([h["date"] for h in history], [h["index"] for h in history], marker="o", color="#0B6CB5")
    ax.set_ylim(0, 100); ax.set_title("Org Debt Index over time", fontsize=9)
    ax.tick_params(labelsize=7); ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)
    return True


# ---------- pdf helpers ----------
styles = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=17, textColor=NAVY, spaceAfter=8)
H2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=13, textColor=ACCENT, spaceBefore=10, spaceAfter=6)
BODY = ParagraphStyle("B", parent=styles["BodyText"], fontSize=9.5, leading=13.5)
SMALL = ParagraphStyle("S", parent=BODY, fontSize=7.8, leading=10)
CELL = ParagraphStyle("C", parent=BODY, fontSize=7.8, leading=9.8)
CELLB = ParagraphStyle("CB", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white)


def esc(x):
    return (str(x) if x is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def table(rows, widths, sev_col=None):
    data = [[Paragraph(esc(c), CELLB) for c in rows[0]]]
    for r in rows[1:]:
        data.append([Paragraph(esc(c), CELL) for c in r])
    t = Table(data, colWidths=widths, repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), NAVY),
          ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
          ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9D3DD")),
          ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if sev_col is not None:
        for i, r in enumerate(rows[1:], start=1):
            k = {"High": "H", "Medium": "M", "Low": "L"}.get(r[sev_col], r[sev_col])
            if k in SEV_COLOR:
                st.append(("TEXTCOLOR", (sev_col, i), (sev_col, i), colors.HexColor(SEV_COLOR[k])))
    t.setStyle(TableStyle(st))
    return t


def bullets(items):
    return [Paragraph(f"&bull;&nbsp;{esc(i)}", BODY) for i in items]


def none_para(msg="None found."):
    return Paragraph(f"<i>{msg}</i>", BODY)


def build(d):
    findings, s = load(d)
    m = compute(findings, s)
    org = s.get("org", {})
    t = s.get("totals", {})
    nar = s.get("narrative", {})
    cur_api = float(org.get("api_version", 0) or 0)
    rate, rate_col = rating(m["index"])
    tmp = os.path.join(d, "_charts"); os.makedirs(tmp, exist_ok=True)
    W = A4[0] - 36 * mm

    out = os.path.join(d, "Salesforce-Tech-Debt-Report.pdf")
    doc = BaseDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                          topMargin=18 * mm, bottomMargin=19 * mm,
                          title="Salesforce Technical Debt Report", author=f"{BRAND} Salesforce Tech Debt Audit (AI-generated)")

    def deco(c, _doc):
        c.saveState()
        c.setFont("Helvetica", 7.5); c.setFillColor(colors.grey)
        x = 18 * mm
        if HAS_LOGO:
            c.drawImage(LOGO, x, 6.2 * mm, 6 * mm, 6 * mm, mask="auto"); x += 7.5 * mm
        c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 7.5)
        c.drawString(x, 9.8 * mm, f"Provided by {BRAND}")
        c.setFillColor(colors.grey); c.setFont("Helvetica", 7)
        c.drawString(x, 6.6 * mm, f"{BRAND_URL}  |  {org.get('name', '')}  |  {org.get('audit_date', '')}")
        c.setStrokeColor(colors.HexColor("#D5DDE6")); c.setLineWidth(0.4); c.line(18 * mm, 13.5 * mm, A4[0] - 18 * mm, 13.5 * mm)
        c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 7.5); c.drawRightString(A4[0] - 18 * mm, 9.8 * mm, f"Page {c.getPageNumber()}")
        c.setFillColor(colors.grey); c.setFont("Helvetica-Oblique", 7)
        c.drawRightString(A4[0] - 18 * mm, 6.6 * mm, "AI-generated report. Verify before acting.")
        c.restoreState()

    def cover(c, _doc):
        c.saveState()
        c.setFillColor(NAVY); c.rect(0, A4[1] - 95 * mm, A4[0], 95 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 26)
        c.drawString(20 * mm, A4[1] - 45 * mm, "Salesforce Technical Debt Report")
        c.setFillColor(colors.HexColor("#7FC4FF")); c.setFont("Helvetica-Bold", 9)
        c.drawString(20 * mm, A4[1] - 32 * mm, "SALESFORCE ORG HEALTH ASSESSMENT")
        if HAS_LOGO:
            c.drawImage(LOGO, A4[0] - 42 * mm, A4[1] - 30 * mm, 22 * mm, 22 * mm, mask="auto")
        c.setFillColor(colors.white); c.setFont("Helvetica", 12)
        c.drawString(20 * mm, A4[1] - 57 * mm, f"{org.get('name', '')}  ({org.get('id', '')})")
        c.drawString(20 * mm, A4[1] - 65 * mm, f"Audit date: {org.get('audit_date', '')}   |   API v{org.get('api_version', '')}   |   {org.get('edition', '')}")
        # index badge
        cx, cy = A4[0] / 2, A4[1] - 150 * mm
        c.setFillColor(colors.HexColor(rate_col)); c.circle(cx, cy, 32 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white); c.circle(cx, cy, 25 * mm, fill=1, stroke=0)
        c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 40); c.drawCentredString(cx, cy - 5 * mm, str(m["index"]))
        c.setFont("Helvetica", 10); c.drawCentredString(cx, cy - 13 * mm, "Org Debt Index / 100")
        c.setFont("Helvetica-Bold", 16); c.setFillColor(colors.HexColor(rate_col))
        c.drawCentredString(cx, cy - 42 * mm, f"Rating: {rate}")
        c.setFillColor(NAVY); c.setFont("Helvetica", 11)
        c.drawCentredString(cx, cy - 52 * mm, f"{len(findings)} findings  -  {m['by_sev'].get('H', 0)} High  -  {m['by_sev'].get('M', 0)} Medium  -  {m['by_sev'].get('L', 0)} Low")
        # provided-by card
        bx, by, bw, bh = 20 * mm, 30 * mm, A4[0] - 40 * mm, 30 * mm
        c.setFillColor(LIGHT); c.roundRect(bx, by, bw, bh, 3 * mm, fill=1, stroke=0)
        tx = bx + 6 * mm
        if HAS_LOGO:
            c.drawImage(LOGO, bx + 5 * mm, by + 4 * mm, 22 * mm, 22 * mm, mask="auto"); tx = bx + 32 * mm
        c.setFillColor(colors.grey); c.setFont("Helvetica", 8)
        c.drawString(tx, by + 21 * mm, "THIS REPORT IS PROVIDED BY")
        c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 15)
        c.drawString(tx, by + 14 * mm, BRAND)
        c.setFont("Helvetica", 8.5); c.setFillColor(colors.HexColor("#3A4A5E"))
        c.drawString(tx, by + 8.5 * mm, "Salesforce and Agentforce training, mentorship and free tools for the community.")
        c.setFillColor(ACCENT); c.setFont("Helvetica-Bold", 8.5)
        c.drawString(tx, by + 3.8 * mm, BRAND_URL)
        c.setFont("Helvetica-Oblique", 7.3); c.setFillColor(colors.grey)
        c.drawCentredString(cx, 21 * mm, "Generated with the help of AI and may contain errors or omissions. Read-only audit: items marked for removal are candidates to review.")
        c.drawCentredString(cx, 16.5 * mm, "Not affiliated with or endorsed by Salesforce, Inc. See the Disclaimer and Legal Notice at the end of this report.")
        c.restoreState()

    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
    doc.addPageTemplates([PageTemplate(id="cover", frames=[frame], onPage=cover),
                          PageTemplate(id="body", frames=[frame], onPage=deco)])
    from reportlab.platypus.doctemplate import NextPageTemplate
    S = [NextPageTemplate("body"), PageBreak()]

    # 1 Executive summary
    S.append(Paragraph("1. Executive summary", H1))
    if nar.get("executive_summary"):
        for p in nar["executive_summary"].split("\n\n"):
            S.append(Paragraph(esc(p), BODY)); S.append(Spacer(1, 4))
    kpis = [["Org Debt Index", "Rating", "Findings", "High", "Medium", "Low"],
            [str(m["index"]), rate, str(len(findings)), str(m["by_sev"].get("H", 0)),
             str(m["by_sev"].get("M", 0)), str(m["by_sev"].get("L", 0))]]
    S += [Spacer(1, 6), table(kpis, [W / 6] * 6), Spacer(1, 8)]
    chart_severity(m["by_sev"], os.path.join(tmp, "sev.png"))
    chart_categories(m["by_cat"], os.path.join(tmp, "cat.png"))
    S.append(Table([[Image(os.path.join(tmp, "sev.png"), 62 * mm, 62 * mm),
                     Image(os.path.join(tmp, "cat.png"), 82 * mm, 62 * mm)]], colWidths=[W * 0.42, W * 0.58]))
    if nar.get("key_risks"):
        S.append(Paragraph("Key risks", H2)); S += bullets(nar["key_risks"])
    prev = s.get("history") or []
    if prev:
        S.append(Paragraph("Trend", H2))
        last = prev[-1]
        S.append(Paragraph(f"Previous audit {esc(last['date'])}: index {last['index']} -> now {m['index']}"
                           f" ({'improved' if m['index'] < last['index'] else 'worse' if m['index'] > last['index'] else 'no change'}).", BODY))
        if chart_trend(prev + [{"date": org.get("audit_date", "now"), "index": m["index"]}], os.path.join(tmp, "trend.png")):
            S.append(Image(os.path.join(tmp, "trend.png"), W, W * 2.2 / 7))

    # 2 Org profile & scoring
    S += [PageBreak(), Paragraph("2. Org profile and how the score was calculated", H1)]
    prof = [["Item", "Count"]] + [[k.replace("_", " ").title(), str(v)] for k, v in t.items()]
    S += [table(prof, [W * 0.6, W * 0.4]), Spacer(1, 8)]
    S.append(Paragraph(
        f"Points: High = 5, Medium = 2, Low = 0.5. Total points = <b>{m['points']:g}</b>. "
        f"Size base = custom fields + Apex classes + flows = <b>{m['denom']}</b>. "
        f"Org Debt Index = min(100, points / size base x 100) = <b>{m['index']}</b>. "
        "Bands: 0-15 Healthy, 16-35 Moderate, 36-60 High, 61-100 Critical.", BODY))

    # 3 Top objects
    S.append(Paragraph("3. Objects with the most debt", H1))
    objs = sorted(m["by_obj"].items(), key=lambda kv: -kv[1][0])[:15]
    if objs:
        rows = [["Object", "Points", "High", "Medium", "Low"]] + [
            [o, f"{v[0]:g}", v[1].get("H", 0), v[1].get("M", 0), v[1].get("L", 0)] for o, v in objs]
        S.append(table(rows, [W * 0.4, W * 0.15, W * 0.15, W * 0.15, W * 0.15]))
    else:
        S.append(none_para())

    # 4 Fix first
    S += [PageBreak(), Paragraph("4. Fix first - all High findings", H1)]
    hi = [r for r in findings if r["severity"] == "H"]
    hi.sort(key=lambda r: (r["category"], r.get("object", ""), r["rule_id"]))
    if hi:
        rows = [["Rule", "Category", "Object", "Component", "Detail", "Suggested action", "Effort"]] + [
            [r["rule_id"], r["category"], r.get("object", ""), r["component_name"], r["detail"],
             r["suggested_action"], r.get("effort", "")] for r in hi]
        S.append(table(rows, [W * .07, W * .11, W * .11, W * .17, W * .25, W * .22, W * .07]))
    else:
        S.append(none_para("No High findings."))

    # 5 Automation migration
    S += [PageBreak(), Paragraph("5. Workflow Rule and Process Builder migration", H1)]
    mig = s.get("migration", [])
    if mig:
        cnt = Counter(x.get("readiness") for x in mig)
        ready = round(100 * cnt.get("Easy", 0) / len(mig))
        S.append(Paragraph(f"<b>{len(mig)}</b> legacy automations still active. Flow Migration Readiness: "
                           f"<b>{ready}%</b> easy to migrate (Easy {cnt.get('Easy', 0)}, Medium {cnt.get('Medium', 0)}, "
                           f"Hard {cnt.get('Hard', 0)}). Salesforce has ended support for Workflow Rules and Process Builder.", BODY))
        S.append(Spacer(1, 6))
        rows = [["Type", "Name", "Object", "Actions", "Readiness", "Notes"]] + [
            [x.get("type"), x.get("name"), x.get("object"), x.get("actions"), x.get("readiness"), x.get("notes")] for x in mig]
        S.append(table(rows, [W * .13, W * .2, W * .12, W * .2, W * .1, W * .25]))
    else:
        S.append(none_para("No active Workflow Rules or Process Builders."))
    stack = [r for r in findings if r["rule_id"] in ("A6", "A7")]
    S.append(Paragraph("Objects with stacked automation", H2))
    if stack:
        S.append(table([["Object", "Detail"]] + [[r.get("object"), r["detail"]] for r in stack], [W * .25, W * .75]))
    else:
        S.append(none_para())

    # 6 Fields
    S += [PageBreak(), Paragraph("6. Field cleanup candidates", H1),
          Paragraph("<b>Deletion candidates - review required.</b> Integrations, reports, formulas and dynamic Apex "
                    "may use a field without showing in dependency data.", BODY), Spacer(1, 4)]
    fr = [r for r in findings if r["rule_id"] in ("F1", "F2", "F3")]
    if fr:
        rows = [["Rule", "Sev", "Object", "Field", "Detail"]] + [
            [r["rule_id"], SEV_NAME.get(r["severity"]), r.get("object"), r["component_name"], r["detail"]] for r in fr]
        S.append(table(rows, [W * .07, W * .1, W * .15, W * .25, W * .43], sev_col=1))
    else:
        S.append(none_para())
    imp = s.get("field_impact", [])
    S.append(Paragraph("Before-you-delete impact sheet", H2))
    if imp:
        rows = [["Object.Field", "Fill %", "Metadata dependencies", "Source hits", "Verdict"]] + [
            [f"{x['object']}.{x['field']}", x.get("fill_pct"), "; ".join(x.get("dependencies", [])) or "none found",
             x.get("source_hits", 0), x.get("verdict", "")] for x in imp]
        S.append(table(rows, [W * .25, W * .08, W * .37, W * .1, W * .2]))
    else:
        S.append(none_para())
    lim = [r for r in findings if r["rule_id"] in ("F5", "F6", "F4")]
    if lim:
        S.append(Paragraph("Other field and layout findings", H2))
        S.append(table([["Rule", "Object", "Component", "Detail"]] + [
            [r["rule_id"], r.get("object"), r["component_name"], r["detail"]] for r in lim], [W * .08, W * .17, W * .3, W * .45]))

    # 7 Code
    S += [PageBreak(), Paragraph("7. Code health", H1)]
    cov = s.get("coverage", {}).get("org_pct")
    S.append(Paragraph(f"Org-wide Apex coverage: <b>{cov if cov is not None else 'not available'}%</b>. "
                       f"Current API version: <b>{org.get('api_version', '')}</b>.", BODY))
    if chart_api(s.get("api_versions", {}), cur_api, os.path.join(tmp, "api.png")):
        S.append(Image(os.path.join(tmp, "api.png"), W, W * 2.6 / 7))
    cr = [r for r in findings if r["category"] == "Code"]
    if cr:
        rows = [["Rule", "Sev", "Component", "Detail", "Evidence"]] + [
            [r["rule_id"], SEV_NAME.get(r["severity"]), r["component_name"], r["detail"], r.get("evidence_file", "")] for r in cr]
        S.append(table(rows, [W * .07, W * .1, W * .23, W * .38, W * .22], sev_col=1))
    else:
        S.append(none_para())

    # 8 Reports & UI
    S += [PageBreak(), Paragraph("8. Reports, templates and UI clutter", H1)]
    ru = [r for r in findings if r["category"] == "Reports & UI"]
    if ru:
        agg = Counter((r["rule_id"], r["component_type"]) for r in ru)
        S.append(table([["Rule", "Component type", "Count"]] + [[k[0], k[1], v] for k, v in sorted(agg.items())],
                       [W * .15, W * .6, W * .25]))
        S.append(Paragraph("Full list is in the appendix and findings.csv.", SMALL))
    else:
        S.append(none_para())

    # 9 Security, access & licences
    S.append(Paragraph("9. Security, access and licence clutter", H1))
    sr = [r for r in findings if r["category"] == "Security"]
    if sr:
        S.append(Paragraph("<b>Deletion candidates - review required.</b> Folder sharing, manual sharing, Omni-Channel "
                           "skills-based routing and external tools may use a permission set, queue or group without "
                           "showing in this audit.", BODY))
        parts = [("Unused permission sets and permission set groups", ("S1", "S6")),
                 ("Queues and public groups with no active users", ("S7", "S8")),
                 ("Profiles, users and ownership", None)]
        grouped = {"S1", "S6", "S7", "S8"}
        for title, rules in parts:
            part = [r for r in sr if (r["rule_id"] in rules if rules else r["rule_id"] not in grouped)]
            S.append(Paragraph(title, H2))
            if part:
                rows = [["Rule", "Sev", "Type", "Component", "Detail"]] + [
                    [r["rule_id"], SEV_NAME.get(r["severity"]), r.get("component_type", ""), r["component_name"],
                     r["detail"]] for r in part]
                S.append(table(rows, [W * .06, W * .10, W * .18, W * .25, W * .41], sev_col=1))
            else:
                S.append(none_para())
    else:
        S.append(none_para())

    # 10 Storage
    S.append(Paragraph("10. Storage", H1))
    st = s.get("storage", {})
    if st:
        rows = [["Metric", "Value"]]
        if "data_used_mb" in st:
            rows.append(["Data storage", f"{st['data_used_mb']} / {st.get('data_max_mb', '?')} MB"])
        if "file_used_mb" in st:
            rows.append(["File storage", f"{st['file_used_mb']} / {st.get('file_max_mb', '?')} MB"])
        if "attachments_count" in st:
            rows.append(["Legacy Attachments (move to Files)", f"{st['attachments_count']} ({st.get('attachments_mb', '?')} MB)"])
        for o in st.get("top_objects", []):
            rows.append([f"Records: {o['object']}", f"{o['records']:,}"])
        S.append(table(rows, [W * .6, W * .4]))
    stf = [r for r in findings if r["category"] == "Storage"]
    if stf:
        S.append(Spacer(1, 4))
        S.append(table([["Rule", "Detail"]] + [[r["rule_id"], r["detail"]] for r in stf], [W * .1, W * .9]))

    # 11 Plan
    S += [PageBreak(), Paragraph("11. Cleanup plan", H1)]
    for key, title in (("plan_30", "First 30 days"), ("plan_60", "Days 31-60"), ("plan_90", "Days 61-90")):
        S.append(Paragraph(title, H2)); S += bullets(nar.get(key, [])) or [none_para("-")]
    S.append(Paragraph("Safe removal steps for any component", H2))
    S += bullets(["Back up metadata (sf project retrieve start) and export field data.",
                  "Confirm with the business owner and check integrations / external systems.",
                  "Hide first: remove from layouts and revoke field access; deactivate automation.",
                  "Wait one full business cycle (30 days, or a month-end/quarter-end).",
                  "Delete in a sandbox, run all tests, then deploy to production.",
                  "Re-run this audit and compare the Org Debt Index."])

    # 12 Gaps & method
    S.append(Paragraph("12. Coverage gaps and method", H1))
    S += bullets(s.get("gaps", [])) or [none_para("No gaps recorded.")]
    S.append(Spacer(1, 4))
    S.append(Paragraph("Rules applied (finding counts):", BODY))
    S.append(table([["Rule", "Findings"]] + [[k, v] for k, v in sorted(m["by_rule"].items())], [W * .3, W * .2]))

    # Appendix
    S += [PageBreak(), Paragraph("Appendix - all findings", H1)]
    order = {"H": 0, "M": 1, "L": 2}
    allf = sorted(findings, key=lambda r: (order.get(r["severity"], 3), r["category"], r.get("object", "")))
    rows = [["ID", "Rule", "Sev", "Category", "Object", "Component", "Detail"]] + [
        [r["finding_id"], r["rule_id"], SEV_NAME.get(r["severity"]), r["category"], r.get("object", ""),
         r["component_name"], r["detail"]] for r in allf]
    S.append(table(rows, [W * .09, W * .06, W * .08, W * .11, W * .12, W * .2, W * .34], sev_col=2))

    # Disclaimer
    S += [PageBreak(), Paragraph("Disclaimer and Legal Notice", H1)]
    for title, text in DISCLAIMER:
        S.append(Paragraph(f"<b>{esc(title)}</b>", BODY))
        S.append(Paragraph(esc(text), BODY)); S.append(Spacer(1, 5))
    S.append(Spacer(1, 8))
    about = Paragraph(f"<b>About {BRAND}</b><br/>{BRAND} helps Salesforce professionals and teams learn, build and grow "
                      f"through hands-on Salesforce and Agentforce training, mentorship and free community tools like this audit. "
                      f"Visit <b>{BRAND_URL}</b>.", BODY)
    if HAS_LOGO:
        S.append(Table([[Image(LOGO, 20 * mm, 20 * mm), about]], colWidths=[26 * mm, W - 26 * mm],
                       style=TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
                                         ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)])))
    else:
        S.append(about)
    S.append(Spacer(1, 6))
    S.append(Paragraph(f"Report generated {datetime.date.today().isoformat()} by the {BRAND} Salesforce Tech Debt Audit "
                       f"playbook, run by the user's own AI tool against the user's own Salesforce org.", SMALL))

    doc.build(S)
    return out, m


if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else "debt-audit"
    out, m = build(d)
    print(f"PDF written: {out}  (index {m['index']}, findings {sum(m['by_sev'].values())})")
