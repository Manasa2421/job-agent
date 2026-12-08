"""Creates ready-to-upload documents (Word + PDF): tailored resumes, cover letters, prep sheets."""
import re
from datetime import datetime
from xml.sax.saxutils import escape

import storage

# ---------- helpers ----------


def _safe_name(text: str) -> str:
    text = re.sub(r"[^A-Za-z0-9 _-]+", "", text or "").strip()
    return re.sub(r"\s+", " ", text)[:40] or "Document"


def _file_base(kind: str, company: str, role: str) -> str:
    parts = [kind] + [p for p in (_safe_name(company), _safe_name(role)) if p and p != "Document"]
    return " - ".join(parts) + " " + datetime.now().strftime("%Y-%m-%d %H%M")


def _pdf_text(text: str) -> str:
    """Text for the PDF: characters the PDF font can't draw are replaced, **bold** becomes bold."""
    t = (text or "").replace("‑", "-").replace("•", "-")
    t = t.encode("cp1252", errors="ignore").decode("cp1252")  # drops emoji the PDF font can't draw
    t = re.sub(r"  +", " ", t)
    t = escape(t)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)


def _plain(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text or "")


def _record(kind, title, company, role, files, app_id=0) -> dict:
    data = storage.load()
    doc = {"id": storage.new_id(data), "kind": kind, "title": title, "company": company, "role": role,
           "files": [str(f.relative_to(storage.DATA_DIR)) for f in files], "app_id": app_id or None,
           "created": storage.now()}
    data["documents"].append(doc)
    storage.save(data)
    return doc


def _new_docx():
    import docx
    from docx.shared import Inches, Pt
    d = docx.Document()
    for s in d.sections:
        s.top_margin = s.bottom_margin = Inches(0.6)
        s.left_margin = s.right_margin = Inches(0.75)
    style = d.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    style.paragraph_format.space_after = Pt(2)
    return d


def _docx_par(d, text, size=None, bold=False, italic=False, align=None, space_after=2, space_before=0):
    from docx.shared import Pt
    p = d.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(space_before)
    if align == "center":
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for i, chunk in enumerate(re.split(r"\*\*(.+?)\*\*", text or "")):
        if not chunk:
            continue
        run = p.add_run(chunk)
        run.bold = bold or i % 2 == 1
        run.italic = italic
        if size:
            run.font.size = Pt(size)
    return p


def _docx_heading(d, text):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    p = _docx_par(d, text.upper(), size=11.5, bold=True, space_before=8, space_after=2)
    border = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "444444")):
        bottom.set(qn(k), v)
    border.append(bottom)
    p._p.get_or_add_pPr().append(border)


def _docx_bullet(d, text):
    from docx.shared import Pt
    p = d.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(1)
    for i, chunk in enumerate(re.split(r"\*\*(.+?)\*\*", text or "")):
        if chunk:
            p.add_run(chunk).bold = i % 2 == 1


def _pdf_styles():
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    base = getSampleStyleSheet()["Normal"]
    return {
        "name": ParagraphStyle("name", parent=base, fontName="Helvetica-Bold", fontSize=18, leading=22, alignment=1),
        "center": ParagraphStyle("center", parent=base, fontSize=10, leading=13, alignment=1),
        "h": ParagraphStyle("h", parent=base, fontName="Helvetica-Bold", fontSize=11.5, leading=14, spaceBefore=8,
                            spaceAfter=3),
        "h1": ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=16, leading=20, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=13, leading=16, spaceBefore=8,
                             spaceAfter=3),
        "h3": ParagraphStyle("h3", parent=base, fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=6,
                             spaceAfter=2),
        "body": ParagraphStyle("body", parent=base, fontSize=10.5, leading=14, spaceAfter=3),
        "small": ParagraphStyle("small", parent=base, fontName="Helvetica-Oblique", fontSize=10, leading=13),
        "bullet": ParagraphStyle("bullet", parent=base, fontSize=10.5, leading=13.5, leftIndent=14,
                                 bulletIndent=4, spaceAfter=1.5),
    }


def _pdf_build(path, flow):
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate
    SimpleDocTemplate(str(path), pagesize=letter, leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                      topMargin=0.6 * inch, bottomMargin=0.6 * inch).build(flow)


def _pdf_heading_line(flow):
    from reportlab.platypus import HRFlowable
    flow.append(HRFlowable(width="100%", thickness=0.6, color="#444444", spaceBefore=0, spaceAfter=4))


# ---------- Resume ----------


@storage.atomic
def create_resume_document(company: str, role: str, resume: dict, app_id: int = 0) -> str:
    from reportlab.platypus import Paragraph
    storage.DOCS_DIR.mkdir(parents=True, exist_ok=True)
    base = _file_base("Resume", company, role)
    docx_path, pdf_path = storage.DOCS_DIR / f"{base}.docx", storage.DOCS_DIR / f"{base}.pdf"
    name = resume.get("name", "")
    contact = " | ".join(x for x in resume.get("contact", []) if x)

    d = _new_docx()
    st = _pdf_styles()
    flow = []
    _docx_par(d, name, size=18, bold=True, align="center", space_after=1)
    flow.append(Paragraph(_pdf_text(name), st["name"]))
    if resume.get("headline"):
        _docx_par(d, resume["headline"], size=11, align="center", space_after=1)
        flow.append(Paragraph(_pdf_text(resume["headline"]), st["center"]))
    if contact:
        _docx_par(d, contact, size=10, align="center", space_after=4)
        flow.append(Paragraph(_pdf_text(contact), st["center"]))

    def section(title):
        _docx_heading(d, title)
        flow.append(Paragraph(_pdf_text(title.upper()), st["h"]))
        _pdf_heading_line(flow)

    def bullets(items):
        for b in items or []:
            if b:
                _docx_bullet(d, b)
                flow.append(Paragraph(_pdf_text(b), st["bullet"], bulletText="•"))

    if resume.get("summary"):
        section("Summary")
        _docx_par(d, resume["summary"])
        flow.append(Paragraph(_pdf_text(resume["summary"]), st["body"]))
    if resume.get("skills"):
        section("Skills")
        for s in resume["skills"]:
            line = f"**{s.get('category', '')}:** {', '.join(s.get('items', []))}" if s.get("category") \
                else ", ".join(s.get("items", []))
            _docx_par(d, line)
            flow.append(Paragraph(_pdf_text(line), st["body"]))
    if resume.get("experience"):
        section("Experience")
        for e in resume["experience"]:
            head = ", ".join(x for x in (e.get("title"), e.get("company")) if x)
            sub = " | ".join(x for x in (e.get("location"), e.get("dates")) if x)
            _docx_par(d, head, bold=True, space_before=4, space_after=0)
            flow.append(Paragraph(f"<b>{_pdf_text(head)}</b>", st["body"]))
            if sub:
                _docx_par(d, sub, italic=True, size=10)
                flow.append(Paragraph(_pdf_text(sub), st["small"]))
            bullets(e.get("bullets"))
    if resume.get("projects"):
        section("Projects")
        for pr in resume["projects"]:
            head = pr.get("name", "") + (f" ({pr['tech']})" if pr.get("tech") else "")
            _docx_par(d, head, bold=True, space_before=3, space_after=0)
            flow.append(Paragraph(f"<b>{_pdf_text(head)}</b>", st["body"]))
            bullets(pr.get("bullets"))
    if resume.get("education"):
        section("Education")
        for ed in resume["education"]:
            head = ", ".join(x for x in (ed.get("degree"), ed.get("school")) if x)
            line = head + (f" | {ed['dates']}" if ed.get("dates") else "")
            _docx_par(d, line, bold=True, space_after=0)
            flow.append(Paragraph(f"<b>{_pdf_text(line)}</b>", st["body"]))
            if ed.get("details"):
                _docx_par(d, ed["details"], size=10)
                flow.append(Paragraph(_pdf_text(ed["details"]), st["body"]))
    if resume.get("certifications"):
        section("Certifications")
        bullets(resume["certifications"])

    d.save(str(docx_path))
    _pdf_build(pdf_path, flow)
    _record("Resume", f"Resume for {role} at {company}", company, role, [docx_path, pdf_path], app_id)
    return (f"Created the tailored resume as Word and PDF: '{docx_path.name}'. The user can download it on the "
            "Documents page (and right below this reply in Chat). Remind them to read it once before uploading.")


# ---------- Cover letter ----------


@storage.atomic
def create_cover_letter_document(company: str, role: str, paragraphs: list, applicant_name: str,
                                 contact_line: str = "", greeting: str = "Dear Hiring Manager,",
                                 closing: str = "Sincerely,", app_id: int = 0) -> str:
    from reportlab.platypus import Paragraph, Spacer
    storage.DOCS_DIR.mkdir(parents=True, exist_ok=True)
    base = _file_base("Cover Letter", company, role)
    docx_path, pdf_path = storage.DOCS_DIR / f"{base}.docx", storage.DOCS_DIR / f"{base}.pdf"
    today = datetime.now().strftime("%B %d, %Y").replace(" 0", " ")
    st = _pdf_styles()
    d = _new_docx()
    flow = []
    blocks = [(applicant_name, True), (contact_line, False), ("", False), (today, False), ("", False),
              (f"Re: {role} at {company}", True), ("", False), (greeting, False)]
    for text, bold in blocks:
        if text == "":
            flow.append(Spacer(1, 6))
            continue
        if text:
            _docx_par(d, text, bold=bold, space_after=4)
            flow.append(Paragraph(f"<b>{_pdf_text(text)}</b>" if bold else _pdf_text(text), st["body"]))
    for para in paragraphs:
        _docx_par(d, para, space_after=8)
        flow.append(Paragraph(_pdf_text(para), st["body"]))
        flow.append(Spacer(1, 4))
    for text in (closing, applicant_name):
        _docx_par(d, text, space_after=4)
        flow.append(Paragraph(_pdf_text(text), st["body"]))
    d.save(str(docx_path))
    _pdf_build(pdf_path, flow)
    _record("Cover letter", f"Cover letter for {role} at {company}", company, role, [docx_path, pdf_path], app_id)
    return (f"Created the cover letter as Word and PDF: '{docx_path.name}'. It's on the Documents page "
            "(and right below this reply in Chat).")


# ---------- Any text document (prep sheets, plans) ----------


def markdown_to_files(title: str, markdown: str, kind: str, company: str = "", role: str = ""):
    from reportlab.platypus import Paragraph
    storage.DOCS_DIR.mkdir(parents=True, exist_ok=True)
    base = _file_base(kind, company, role) if (company or role) else _file_base(kind, title, "")
    docx_path, pdf_path = storage.DOCS_DIR / f"{base}.docx", storage.DOCS_DIR / f"{base}.pdf"
    st = _pdf_styles()
    d = _new_docx()
    flow = []
    _docx_par(d, title, size=16, bold=True, space_after=6)
    flow.append(Paragraph(_pdf_text(title), st["h1"]))
    for raw in (markdown or "").splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip() in ("---", "***"):
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        b = re.match(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)", line)
        if m:
            level = len(m.group(1))
            text = _plain(m.group(2))
            if level == 1 and _plain(text).strip() == title.strip():
                continue
            _docx_par(d, text, size=14 if level <= 2 else 12, bold=True, space_before=8, space_after=3)
            flow.append(Paragraph(_pdf_text(text), st["h2" if level <= 2 else "h3"]))
        elif b:
            _docx_bullet(d, b.group(1))
            flow.append(Paragraph(_pdf_text(b.group(1)), st["bullet"], bulletText="•"))
        elif line.startswith("|"):
            if re.match(r"^\|[\s:|-]+\|$", line):
                continue
            cells = " | ".join(c.strip() for c in line.strip("|").split("|"))
            _docx_par(d, cells)
            flow.append(Paragraph(_pdf_text(cells), st["body"]))
        else:
            _docx_par(d, line.strip(), space_after=5)
            flow.append(Paragraph(_pdf_text(line.strip()), st["body"]))
    d.save(str(docx_path))
    _pdf_build(pdf_path, flow)
    return [docx_path, pdf_path]


@storage.atomic
def create_text_document(title: str, markdown: str, kind: str = "Document", company: str = "",
                         role: str = "") -> str:
    files = markdown_to_files(title, markdown, kind, company, role)
    _record(kind, title, company, role, files)
    return f"Created '{title}' as Word and PDF. It's on the Documents page."


@storage.atomic
def delete_document(doc_id: int) -> None:
    data = storage.load()
    for doc in data["documents"]:
        if doc["id"] == doc_id:
            for f in doc["files"]:
                p = storage.DATA_DIR / f
                if p.exists():
                    p.unlink()
    data["documents"] = [doc for doc in data["documents"] if doc["id"] != doc_id]
    storage.save(data)


def documents_since(stamp: str) -> list:
    return [doc for doc in storage.load()["documents"] if doc["created"] >= stamp]


TOOLS = [
    {
        "name": "create_resume_document",
        "description": (
            "Create a tailored, ATS-friendly resume as Word (.docx) and PDF files for a specific job. First call "
            "get_resume. Use ONLY real facts from the resume and memory: never invent jobs, dates, degrees, "
            "metrics, certifications or skills. You may reorder sections, rephrase bullets and use the job "
            "description's wording where it truthfully describes the user's experience. Keep it to 1-2 pages."),
        "input_schema": {
            "type": "object",
            "properties": {
                "company": {"type": "string"},
                "role": {"type": "string"},
                "app_id": {"type": "integer", "description": "Tracked application id, if any"},
                "resume": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "headline": {"type": "string", "description": "e.g. 'Data Engineer | Python, Spark, Databricks'"},
                        "contact": {"type": "array", "items": {"type": "string"},
                                    "description": "email, phone, city, LinkedIn, GitHub - only as in the resume"},
                        "summary": {"type": "string"},
                        "skills": {"type": "array", "items": {"type": "object", "properties": {
                            "category": {"type": "string"}, "items": {"type": "array", "items": {"type": "string"}}}}},
                        "experience": {"type": "array", "items": {"type": "object", "properties": {
                            "title": {"type": "string"}, "company": {"type": "string"},
                            "location": {"type": "string"}, "dates": {"type": "string"},
                            "bullets": {"type": "array", "items": {"type": "string"}}}}},
                        "projects": {"type": "array", "items": {"type": "object", "properties": {
                            "name": {"type": "string"}, "tech": {"type": "string"},
                            "bullets": {"type": "array", "items": {"type": "string"}}}}},
                        "education": {"type": "array", "items": {"type": "object", "properties": {
                            "degree": {"type": "string"}, "school": {"type": "string"},
                            "dates": {"type": "string"}, "details": {"type": "string"}}}},
                        "certifications": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["name", "experience"],
                },
            },
            "required": ["company", "role", "resume"],
        },
    },
    {
        "name": "create_cover_letter_document",
        "description": (
            "Create a cover letter as Word (.docx) and PDF files. 3-4 short paragraphs, under 350 words, using only "
            "real facts from the resume and memory. Specific to the company and role."),
        "input_schema": {
            "type": "object",
            "properties": {
                "company": {"type": "string"},
                "role": {"type": "string"},
                "applicant_name": {"type": "string"},
                "contact_line": {"type": "string", "description": "email | phone | city"},
                "greeting": {"type": "string"},
                "paragraphs": {"type": "array", "items": {"type": "string"}},
                "closing": {"type": "string"},
                "app_id": {"type": "integer"},
            },
            "required": ["company", "role", "applicant_name", "paragraphs"],
        },
    },
    {
        "name": "create_text_document",
        "description": "Save any written content (a prep sheet, a learning plan, notes) as Word and PDF files.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "markdown": {"type": "string"},
                "kind": {"type": "string", "description": "e.g. 'Prep sheet', 'Learning plan'"},
                "company": {"type": "string"},
                "role": {"type": "string"},
            },
            "required": ["title", "markdown"],
        },
    },
]

FUNCTIONS = {"create_resume_document": create_resume_document,
             "create_cover_letter_document": create_cover_letter_document,
             "create_text_document": create_text_document}
