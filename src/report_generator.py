"""CSV / Excel / PDF / ZIP exports of a screening's results."""
from __future__ import annotations

import io
import zipfile
from datetime import datetime

import pandas as pd

SCORE_NOTE = ("Match Score is the notebook's section-wise semantic similarity between the "
              "Job Description and each resume, min-max scaled to 0-100 within this screening "
              "(100 = closest resume in this batch). It is decision-support information, not a "
              "hiring probability or recommendation. Skills columns are a literal keyword check "
              "and do not affect the ranking.")


def _date(iso):
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(iso).strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return iso


def results_frame(screening: dict, resumes: list[dict]) -> pd.DataFrame:
    rows = []
    for r in resumes:
        rows.append({
            "Job Title": screening["job_title"],
            "Screening Date": _date(screening.get("completed_at") or screening["created_at"]),
            "Rank": r.get("rank"),
            "Candidate Name": r.get("name") or "",
            "Resume Filename": r["original_filename"],
            "Email": r.get("email") or "",
            "Phone": r.get("phone") or "",
            "Match Score (0-100, relative)": r.get("match_score"),
            "Raw Similarity Score": round(r["raw_score"], 4) if r.get("raw_score") is not None else None,
            "Matching Skills": ", ".join(r.get("matched_skills") or []),
            "Missing / Unmatched Skills": ", ".join(r.get("missing_skills") or []),
            "Screening Status": ("Shortlisted" if r.get("shortlisted") else
                                 "Not shortlisted" if r.get("status") == "processed" else
                                 f"Failed: {r.get('error', '')}"),
        })
    return pd.DataFrame(rows)


def to_csv(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")  # BOM so Excel opens UTF-8 correctly


def to_excel(df: pd.DataFrame, screening: dict) -> bytes:
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="Shortlist", index=False, startrow=3)
        ws = xw.sheets["Shortlist"]
        ws["A1"] = f"Resume Screening Report - {screening['job_title']}"
        ws["A1"].font = Font(bold=True, size=14)
        ws["A2"] = SCORE_NOTE
        ws["A2"].alignment = Alignment(wrap_text=False)
        ws["A2"].font = Font(italic=True, size=9, color="555555")
        header_fill = PatternFill("solid", fgColor="4F46E5")
        for cell in ws[4]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
        for i, col in enumerate(df.columns, start=1):
            width = max([len(str(col))] + [len(str(v)) for v in df[col].head(200)]) + 2
            ws.column_dimensions[get_column_letter(i)].width = min(width, 60)
        ws.freeze_panes = "A5"
    return buf.getvalue()


def to_pdf(df: pd.DataFrame, screening: dict, total_resumes: int) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm,
                            title=f"Screening report - {screening['job_title']}")
    styles = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=styles["BodyText"], fontSize=7.5, leading=9.5)
    note = ParagraphStyle("note", parent=styles["BodyText"], fontSize=8, leading=10,
                          textColor=colors.HexColor("#555555"))

    story = [
        Paragraph(f"Resume Screening Report - {escape(screening['job_title'])}", styles["Title"]),
        Paragraph(
            f"Screening date: {escape(_date(screening.get('completed_at') or screening['created_at']))}"
            f" &nbsp;|&nbsp; Resumes screened: {total_resumes}"
            f" &nbsp;|&nbsp; Shortlist size: {len(df)}", styles["Normal"]),
        Spacer(1, 4),
        Paragraph(escape(SCORE_NOTE), note),
        Spacer(1, 8),
    ]
    cols = ["Rank", "Candidate Name", "Resume Filename", "Email", "Phone",
            "Match Score (0-100, relative)", "Matching Skills", "Missing / Unmatched Skills",
            "Screening Status"]
    head = ["Rank", "Candidate", "File", "Email", "Phone", "Score", "Matching skills",
            "Missing skills", "Status"]
    data = [head]
    for _, r in df.iterrows():
        data.append([Paragraph(escape("" if pd.isna(r[c]) else str(r[c])), small) for c in cols])
    widths = [12 * mm, 32 * mm, 38 * mm, 42 * mm, 28 * mm, 14 * mm, 48 * mm, 48 * mm, 22 * mm]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F7FB")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D9DEE8")),
    ]))
    story.append(table)
    doc.build(story)
    return buf.getvalue()


def to_zip(files: list[tuple[str, str]]) -> bytes:
    """``files`` is a list of (absolute path, archive name). Archive names are
    de-duplicated so two candidates with the same filename both survive."""
    buf = io.BytesIO()
    seen = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, arcname in files:
            name, n = arcname, 1
            while name.lower() in seen:
                stem, dot, ext = arcname.rpartition(".")
                name = f"{stem} ({n}).{ext}" if dot else f"{arcname} ({n})"
                n += 1
            seen.add(name.lower())
            zf.write(path, name)
    return buf.getvalue()
