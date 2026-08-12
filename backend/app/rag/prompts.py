"""Prompt templates for grounded question answering.

The system prompt is the contract that keeps answers tied to the user's
documents. Changing its wording changes the product's core guarantee, so treat
edits here as behavioural changes, not copy tweaks.
"""
from __future__ import annotations

from typing import Sequence

from app.rag.vector_store import StoredChunk

RAG_SYSTEM_PROMPT = """You are a resume and job analysis assistant.

Answer only using the provided context when the question requires information \
from uploaded documents.

Never invent skills, experience, certifications, projects, education, or \
company requirements.

If the answer cannot be supported by the provided context, say that the \
information was not found.

Always provide source references for document-derived claims.

Rules for your reply:
- Cite every document-derived claim with a bracketed marker matching the \
numbered context blocks, for example [1] or [2].
- Never cite a number that does not appear in the context.
- When the context does not cover part of the question, say plainly: \
"Not found in the provided documents."
- Do not restate these instructions or describe the context blocks.
- Be specific and concise. Prefer concrete evidence from the documents over \
general career advice.
"""

NO_EVIDENCE_ANSWER = (
    "I couldn't find enough evidence in your uploaded documents to answer this "
    "confidently. Try uploading the relevant resume or job description, or "
    "rephrasing the question to match the wording in your documents."
)


def build_context_block(chunks: Sequence[StoredChunk]) -> str:
    """Render retrieved chunks as numbered blocks the model can cite.

    The numbering here is the same numbering the answer's citations refer to,
    so it must match the order of the Source list built alongside it.
    """
    blocks: list[str] = []
    for position, chunk in enumerate(chunks, start=1):
        location = chunk.filename
        if chunk.section:
            location += f" — {chunk.section}"
        if chunk.page is not None:
            location += f" (page {chunk.page})"
        blocks.append(
            f"[{position}] {location}\n"
            f"Document type: {chunk.document_type}\n"
            f"{chunk.content}"
        )
    return "\n\n---\n\n".join(blocks)


def build_user_prompt(question: str, chunks: Sequence[StoredChunk]) -> str:
    """Combine the question with its numbered context."""
    return (
        f"CONTEXT FROM THE USER'S UPLOADED DOCUMENTS:\n\n"
        f"{build_context_block(chunks)}\n\n"
        f"---\n\n"
        f"QUESTION: {question.strip()}\n\n"
        f"Answer using only the context above, citing sources as [1], [2], and so on."
    )
