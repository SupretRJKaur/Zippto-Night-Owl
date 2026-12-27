"""Build the PDFs, answer Markdown, and privacy-minimized submission ZIP."""
from __future__ import annotations

import csv
import html
import json
import re
import shutil
import zipfile
from pathlib import Path

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT.parent


def read_sql_sections() -> dict[str, str]:
    sections: dict[str, list[str]] = {}
    section_id = None
    for line in (ROOT / "queries.sql").read_text(encoding="utf-8").splitlines():
        match = re.match(r"^-- (Q\d+):", line)
        if match:
            section_id = match.group(1)
            sections[section_id] = []
        elif section_id:
            sections[section_id].append(line)
    return {key: "\n".join(lines).strip() for key, lines in sections.items()}


def markdown_inline(value: str) -> str:
    value = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
    escaped = html.escape(value, quote=False)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"`([^`]+)`", r'<font name="Mono">\1</font>', escaped)
    return escaped


def build_answer_markdown() -> None:
    with (ROOT / "results" / "answer_table.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    sql_sections = read_sql_sections()
    lines = [
        "# Zippto Night Owl: answer table",
        "",
        "Results use cleaned, delivered, non-test orders. Night is 00:00–04:00 IST; launch starts 28 Sep 2026 IST.",
        "",
        "| # | Metric | Answer |",
        "|---:|---|---|",
    ]
    for row in rows:
        metric = row["metric"].replace("|", "\\|").replace("\n", " ")
        answer = row["answer"].replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {row['question']} | {metric} | {answer} |")
    lines.extend(["", "## Queries", ""])
    for row in rows:
        section_id = f"Q{row['question']}"
        query = sql_sections.get(section_id) or row["query"]
        lines.extend([f"### {section_id}: {row['metric']}", "", "```sql", query, "```", ""])
    (ROOT / "results" / "answer_table.md").write_text("\n".join(lines), encoding="utf-8")


def setup_fonts() -> tuple[str, str]:
    regular = Path(r"C:\Windows\Fonts\arial.ttf")
    bold = Path(r"C:\Windows\Fonts\arialbd.ttf")
    if regular.exists() and bold.exists():
        pdfmetrics.registerFont(TTFont("ArialZippto", str(regular)))
        pdfmetrics.registerFont(TTFont("ArialZipptoBold", str(bold)))
        pdfmetrics.registerFont(TTFont("Mono", str(Path(r"C:\Windows\Fonts\consola.ttf"))))
        return "ArialZippto", "ArialZipptoBold"
    return "Helvetica", "Helvetica-Bold"


def make_styles() -> dict[str, ParagraphStyle]:
    regular, bold = setup_fonts()
    return {
        "title": ParagraphStyle("TitleZippto", fontName=bold, fontSize=22, leading=27, textColor=colors.HexColor("#10172A"), spaceAfter=10),
        "h2": ParagraphStyle("H2Zippto", fontName=bold, fontSize=14, leading=18, textColor=colors.HexColor("#1749A5"), spaceBefore=12, spaceAfter=5, keepWithNext=True),
        "h3": ParagraphStyle("H3Zippto", fontName=bold, fontSize=10.5, leading=14, textColor=colors.HexColor("#10172A"), spaceBefore=8, spaceAfter=4, keepWithNext=True),
        "body": ParagraphStyle("BodyZippto", fontName=regular, fontSize=9.2, leading=13.2, textColor=colors.HexColor("#20293B"), spaceAfter=5),
        "bullet": ParagraphStyle("BulletZippto", fontName=regular, fontSize=9.2, leading=13, leftIndent=12, firstLineIndent=-8, spaceAfter=3, textColor=colors.HexColor("#20293B")),
        "small": ParagraphStyle("SmallZippto", fontName=regular, fontSize=7.4, leading=9.3, textColor=colors.HexColor("#263248")),
        "smallwhite": ParagraphStyle("SmallWhiteZippto", fontName=bold, fontSize=7.4, leading=9.3, textColor=colors.white),
        "subtitle": ParagraphStyle("SubtitleZippto", fontName=regular, fontSize=10, leading=14, textColor=colors.HexColor("#57647A"), spaceAfter=12),
    }


def parse_markdown(path: Path, styles: dict[str, ParagraphStyle]) -> list:
    lines = path.read_text(encoding="utf-8").splitlines()
    story: list = []
    index = 0
    in_code = False
    code_lines: list[str] = []
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if stripped.startswith("```"):
            if in_code:
                code = "<br/>".join(markdown_inline(x) for x in code_lines)
                story.append(Paragraph(code, styles["small"]))
                story.append(Spacer(1, 3))
                code_lines = []
                in_code = False
            else:
                in_code = True
            index += 1
            continue
        if in_code:
            code_lines.append(line)
            index += 1
            continue
        if not stripped:
            index += 1
            continue
        if stripped.startswith("|"):
            table_lines = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_lines.append(lines[index].strip())
                index += 1
            cells = [[part.strip() for part in item.strip("|").split("|")] for item in table_lines]
            cells = [row for row in cells if not all(re.fullmatch(r"[:\- ]+", part or " ") for part in row)]
            if not cells:
                continue
            column_count = max(len(row) for row in cells)
            cooked = []
            for row_index, row in enumerate(cells):
                row = row + [""] * (column_count - len(row))
                style = styles["smallwhite"] if row_index == 0 else styles["small"]
                cooked.append([Paragraph(markdown_inline(cell), style) for cell in row])
            available = A4[0] - 32 * mm
            if column_count == 4:
                widths = [8 * mm, 34 * mm, 56 * mm, available - 98 * mm]
            elif column_count == 3:
                widths = [12 * mm, 62 * mm, available - 74 * mm]
            else:
                widths = [available / column_count] * column_count
            table = Table(cooked, colWidths=widths, repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#16345E")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5FA")]),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D7DEEA")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.extend([table, Spacer(1, 7)])
            continue
        if stripped == "---":
            story.append(Spacer(1, 7))
            index += 1
            continue
        if stripped.startswith("# "):
            story.append(Paragraph(markdown_inline(stripped[2:]), styles["title"]))
        elif stripped.startswith("## "):
            story.append(Paragraph(markdown_inline(stripped[3:]), styles["h2"]))
        elif stripped.startswith("### "):
            story.append(Paragraph(markdown_inline(stripped[4:]), styles["h3"]))
        elif stripped.startswith("> "):
            story.append(Paragraph(markdown_inline(stripped[2:]), styles["subtitle"]))
        elif stripped.startswith("- "):
            story.append(Paragraph("• " + markdown_inline(stripped[2:]), styles["bullet"]))
        elif re.match(r"^\d+\.\s", stripped):
            story.append(Paragraph("• " + markdown_inline(re.sub(r"^\d+\.\s", "", stripped)), styles["bullet"]))
        else:
            story.append(Paragraph(markdown_inline(stripped), styles["body"]))
        index += 1
    return story


def build_pdf(source: Path, destination: Path) -> None:
    styles = make_styles()
    doc = SimpleDocTemplate(
        str(destination), pagesize=A4, rightMargin=16 * mm, leftMargin=16 * mm,
        topMargin=18 * mm, bottomMargin=16 * mm, title=source.stem.replace("_", " ").title(),
        author="Zippto Night Owl Analysis",
    )

    def page_chrome(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#D7DEEA"))
        canvas.line(16 * mm, A4[1] - 12 * mm, A4[0] - 16 * mm, A4[1] - 12 * mm)
        canvas.setFont("ArialZippto" if "ArialZippto" in pdfmetrics.getRegisteredFontNames() else "Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#627087"))
        canvas.drawString(16 * mm, 9 * mm, "Zippto Night Owl · Data Analyst project")
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(parse_markdown(source, styles), onFirstPage=page_chrome, onLaterPages=page_chrome)


def verify_outputs() -> None:
    data = json.loads((ROOT / "results" / "dashboard_data.json").read_text(encoding="utf-8"))
    expected = next(x for x in data["slices"] if x["city"] == "All" and x["band"] == "Night" and x["week"] == "All" and x["arm"] == "All")
    assert round(expected["contribution_per_order"], 2) == -21.52, expected
    assert round(data["experiment"]["weekly_lift"][0]["lift_pct"]) == 37
    assert round(data["experiment"]["weekly_lift"][-1]["lift_pct"]) == 0
    for path in [ROOT / "report" / "report.pdf", ROOT / "report" / "cfo_memo.pdf"]:
        reader = PdfReader(str(path))
        assert len(reader.pages) >= 1, path
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        assert "21.52" in text, path
    with zipfile.ZipFile(OUTPUTS / "zippto_night_owl_repo.zip") as archive:
        names = archive.namelist()
        assert "app/dashboard.py" in names
        assert "report/report.pdf" in names
        assert "results/answer_table.md" in names
        assert not any(name.endswith("orders.csv") or name.endswith("customers.csv") for name in names)


def main() -> None:
    (ROOT / "report").mkdir(exist_ok=True)
    shutil.copy2(ROOT / "REPORT.md", ROOT / "report" / "report.md")
    shutil.copy2(ROOT / "CFO_MEMO.md", ROOT / "report" / "cfo_memo.md")
    shutil.copy2(ROOT / "output" / "answer_table.csv", ROOT / "results" / "answer_table.csv")
    shutil.copy2(ROOT / "output" / "dashboard_data.json", ROOT / "results" / "dashboard_data.json")
    dashboard_data_path = ROOT / "results" / "dashboard_data.json"
    dashboard_data = json.loads(dashboard_data_path.read_text(encoding="utf-8"))
    sql_sections = read_sql_sections()
    for answer in dashboard_data["answers"]:
        answer["query"] = sql_sections.get(f"Q{answer['question']}", answer.get("query", ""))
    dashboard_data_path.write_text(json.dumps(dashboard_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    shutil.copy2(ROOT / "output" / "experiment_weekly_lift.csv", ROOT / "results" / "experiment_weekly_lift.csv")
    build_answer_markdown()
    build_pdf(ROOT / "report" / "report.md", ROOT / "report" / "report.pdf")
    build_pdf(ROOT / "report" / "cfo_memo.md", ROOT / "report" / "cfo_memo.pdf")

    include = [
        "README.md", "AI_JUDGMENT.md", "requirements.txt", "analyze.py", "queries.sql",
        "CFO_MEMO.md", "REPORT.md", "WALKTHROUGH_NOTES.md", "submission_blurb.txt",
        "app/dashboard.py", "report/report.md", "report/cfo_memo.md", "report/report.pdf", "report/cfo_memo.pdf",
        "results/answer_table.csv", "results/answer_table.md", "results/dashboard_data.json", "results/experiment_weekly_lift.csv",
    ]
    archive_path = OUTPUTS / "zippto_night_owl_repo.zip"
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=7) as archive:
        for relative in include:
            archive.write(ROOT / relative, arcname=relative)
    verify_outputs()
    print(f"Created {archive_path}")
    print("Verified: baseline filtered night margin rounds to -21.52; week-1 lift rounds to 37%; week-8 lift rounds to zero.")
    print(f"Report pages: {len(PdfReader(str(ROOT / 'report' / 'report.pdf')).pages)}")
    print(f"CFO memo pages: {len(PdfReader(str(ROOT / 'report' / 'cfo_memo.pdf')).pages)}")


if __name__ == "__main__":
    main()
