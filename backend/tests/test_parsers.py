"""Parsing must handle all four formats and fail loudly on bad input."""
from pathlib import Path

import pytest

from app.core.exceptions import DocumentParseError
from app.rag.parsers import ParsedPage, clean_text, parse_document

SAMPLES = Path(__file__).resolve().parent.parent.parent / "samples"


def test_parses_txt(tmp_path: Path) -> None:
    path = tmp_path / "a.txt"
    path.write_text("Skills\nJava, Python", encoding="utf-8")
    pages = parse_document(path, "txt")
    assert len(pages) == 1
    assert "Java" in pages[0].text


def test_parses_markdown_and_strips_syntax(tmp_path: Path) -> None:
    path = tmp_path / "a.md"
    path.write_text("# Heading\n\n**Bold** and `code` and [link](http://x.com)", encoding="utf-8")
    text = parse_document(path, "md")[0].text
    assert "Heading" in text
    assert "**" not in text
    assert "http://x.com" not in text
    assert "link" in text


def test_parses_docx(tmp_path: Path) -> None:
    from docx import Document as DocxDocument

    path = tmp_path / "a.docx"
    document = DocxDocument()
    document.add_paragraph("SKILLS")
    document.add_paragraph("Spring Boot, MySQL")
    document.save(path)

    text = parse_document(path, "docx")[0].text
    assert "Spring Boot" in text


@pytest.mark.filterwarnings(
    "ignore:ast.NameConstant is deprecated:DeprecationWarning"
)
def test_parses_pdf_with_page_numbers(tmp_path: Path) -> None:
    # reportlab (a test-only dependency, see requirements.txt) triggers this
    # deprecation warning internally on import under Python 3.12; it is not
    # our code, so it is suppressed narrowly for this test only.
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas

    path = tmp_path / "a.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.drawString(72, 720, "SKILLS Java Spring Boot")
    pdf.showPage()
    pdf.drawString(72, 720, "EDUCATION B.Tech")
    pdf.showPage()
    pdf.save()

    pages = parse_document(path, "pdf")
    assert len(pages) == 2
    assert pages[0].page == 1
    assert pages[1].page == 2
    assert "Java" in pages[0].text


def test_unsupported_extension_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "a.xyz"
    path.write_text("data", encoding="utf-8")
    with pytest.raises(DocumentParseError, match="Unsupported"):
        parse_document(path, "xyz")


def test_empty_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "empty.txt"
    path.write_text("   \n\n  ", encoding="utf-8")
    with pytest.raises(DocumentParseError, match="no readable text"):
        parse_document(path, "txt")


def test_corrupt_pdf_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4 this is not actually a pdf")
    with pytest.raises(DocumentParseError):
        parse_document(path, "pdf")


def test_missing_file_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(DocumentParseError, match="not found"):
        parse_document(tmp_path / "ghost.txt", "txt")


def test_clean_collapses_whitespace_and_strips_control_chars() -> None:
    assert clean_text("Java   \t Spring\x00Boot") == "Java Spring Boot"


def test_clean_preserves_paragraph_breaks() -> None:
    assert clean_text("SKILLS\n\n\n\nJava") == "SKILLS\n\nJava"


def test_clean_removes_repeated_page_furniture() -> None:
    assert "Page 3 of 9" not in clean_text("Java\nPage 3 of 9\nSpring")


def test_clean_dehyphenates_line_wrapped_words() -> None:
    assert "microservices" in clean_text("micro-\nservices")


def test_sample_resume_parses(tmp_path: Path) -> None:
    pages = parse_document(SAMPLES / "sample_resume.txt", "txt")
    assert "Spring Boot" in pages[0].text


def test_password_protected_pdf_reports_that_not_corruption(tmp_path: Path) -> None:
    """An encrypted PDF must say so, not be misreported as corrupt."""
    pytest.importorskip("reportlab")
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas

    plain = tmp_path / "plain.pdf"
    pdf = canvas.Canvas(str(plain))
    pdf.drawString(72, 720, "SKILLS Java Spring Boot")
    pdf.showPage()
    pdf.save()

    encrypted = tmp_path / "locked.pdf"
    writer = PdfWriter()
    for page in PdfReader(str(plain)).pages:
        writer.add_page(page)
    writer.encrypt("a-password-we-do-not-know")
    with encrypted.open("wb") as handle:
        writer.write(handle)

    with pytest.raises(DocumentParseError) as caught:
        parse_document(encrypted, "pdf")

    assert "password protected" in str(caught.value).lower()
    assert "corrupt" not in str(caught.value).lower()


def test_programming_errors_are_not_reported_as_corrupt_pdfs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bug in our own code must surface, not masquerade as a bad file."""
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas

    path = tmp_path / "fine.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.drawString(72, 720, "SKILLS Java")
    pdf.showPage()
    pdf.save()

    def _boom(_: str) -> str:
        raise AttributeError("simulated bug in our own cleaning code")

    monkeypatch.setattr("app.rag.parsers.clean_text", _boom)

    with pytest.raises(AttributeError, match="simulated bug"):
        parse_document(path, "pdf")
