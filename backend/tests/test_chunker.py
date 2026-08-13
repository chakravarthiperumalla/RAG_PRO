"""Chunking must respect section boundaries, not just character counts."""
from app.models import DocumentType
from app.rag.chunker import Chunk, chunk_pages
from app.rag.parsers import ParsedPage

RESUME = """ALEX MORGAN
Backend Engineer

SKILLS
Java, Spring Boot, MySQL, AWS, REST APIs

EXPERIENCE
Software Engineer at Nimbus Systems from 2022 to present.
Built twelve REST endpoints in Spring Boot.

PROJECTS
Travel and Tourism Booking Platform using Spring Boot and MySQL.

EDUCATION
B.Tech Computer Science, JNTU Hyderabad, 2021

CERTIFICATIONS
AWS Certified Cloud Practitioner
"""

JOB_DESCRIPTION = """Associate Backend Engineer

RESPONSIBILITIES
Design and operate REST APIs across client products.

REQUIRED SKILLS
Java and Spring Boot. MySQL. Docker and Kubernetes.

PREFERRED QUALIFICATIONS
Kafka, AWS, Temporal.
"""


def _sections(chunks: list[Chunk]) -> set[str]:
    return {chunk.section for chunk in chunks if chunk.section}


def test_resume_sections_are_detected() -> None:
    chunks = chunk_pages([ParsedPage(page=1, text=RESUME)], DocumentType.RESUME)
    found = _sections(chunks)
    assert {"Skills", "Experience", "Projects", "Education", "Certifications"} <= found


def test_job_description_sections_are_detected() -> None:
    chunks = chunk_pages(
        [ParsedPage(page=None, text=JOB_DESCRIPTION)], DocumentType.JOB_DESCRIPTION
    )
    found = _sections(chunks)
    assert {"Responsibilities", "Requirements", "Qualifications"} <= found


def test_skills_and_education_do_not_share_a_chunk() -> None:
    chunks = chunk_pages([ParsedPage(page=1, text=RESUME)], DocumentType.RESUME)
    for chunk in chunks:
        assert not ("Java, Spring Boot" in chunk.content and "B.Tech" in chunk.content)


def test_indexes_are_contiguous_from_zero() -> None:
    chunks = chunk_pages([ParsedPage(page=1, text=RESUME)], DocumentType.RESUME)
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))


def test_page_number_is_carried_through() -> None:
    chunks = chunk_pages([ParsedPage(page=7, text=RESUME)], DocumentType.RESUME)
    assert all(chunk.page == 7 for chunk in chunks)


def test_long_section_is_split_and_keeps_its_label() -> None:
    body = "Built REST endpoints in Spring Boot. " * 120
    pages = [ParsedPage(page=1, text=f"EXPERIENCE\n{body}")]
    chunks = chunk_pages(pages, DocumentType.RESUME, chunk_size=400, chunk_overlap=50)
    assert len(chunks) > 1
    assert all(chunk.section == "Experience" for chunk in chunks)


def test_split_chunks_respect_the_size_limit() -> None:
    body = "Spring Boot and MySQL experience. " * 200
    chunks = chunk_pages(
        [ParsedPage(page=1, text=f"EXPERIENCE\n{body}")],
        DocumentType.RESUME, chunk_size=300, chunk_overlap=40,
    )
    assert all(len(chunk.content) <= 360 for chunk in chunks)


def test_text_with_no_headings_still_chunks() -> None:
    chunks = chunk_pages(
        [ParsedPage(page=None, text="Just some prose with no headings at all.")],
        DocumentType.OTHER,
    )
    assert len(chunks) == 1
    assert chunks[0].section is None


def test_empty_pages_produce_no_chunks() -> None:
    assert chunk_pages([ParsedPage(page=1, text="   ")], DocumentType.RESUME) == []


def test_multiple_pages_produce_continuous_indexes() -> None:
    pages = [ParsedPage(page=1, text=RESUME), ParsedPage(page=2, text=RESUME)]
    chunks = chunk_pages(pages, DocumentType.RESUME)
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))
    assert {chunk.page for chunk in chunks} == {1, 2}


def test_heading_variants_are_recognised() -> None:
    for heading in ["TECHNICAL SKILLS", "Core Skills", "Skills & Tools", "Skills:"]:
        chunks = chunk_pages(
            [ParsedPage(page=1, text=f"{heading}\nJava and Python")], DocumentType.RESUME
        )
        assert chunks[0].section == "Skills", heading


def test_chunk_text_carries_its_own_section_heading() -> None:
    """A chunk must contain its heading, or lexical search cannot find it."""
    chunks = chunk_pages(
        [ParsedPage(page=1, text="REQUIRED SKILLS\nJava and Spring Boot. Docker and Kubernetes.")],
        DocumentType.JOB_DESCRIPTION,
    )

    assert len(chunks) == 1
    assert chunks[0].section == "Requirements"
    assert "Requirements" in chunks[0].content, (
        "the chunk does not contain its own heading, so BM25 scores it zero "
        "for a query about requirements"
    )
    assert "Docker and Kubernetes" in chunks[0].content


def test_the_canonical_name_is_used_not_the_raw_heading() -> None:
    """Different wordings of one section must index the same vocabulary."""
    for heading in ["REQUIRED SKILLS", "Minimum Qualifications", "What you'll need"]:
        chunks = chunk_pages(
            [ParsedPage(page=1, text=f"{heading}\nJava and Spring Boot")],
            DocumentType.JOB_DESCRIPTION,
        )
        assert chunks[0].content.startswith("Requirements"), heading


def test_unlabelled_text_is_unchanged() -> None:
    """Text with no heading must not gain a phantom one."""
    chunks = chunk_pages(
        [ParsedPage(page=None, text="Just prose with no headings at all.")],
        DocumentType.OTHER,
    )
    assert chunks[0].section is None
    assert chunks[0].content == "Just prose with no headings at all."
