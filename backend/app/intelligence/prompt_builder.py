"""Natural conversational prompt builder with strict grounding and anti-AI-cliche rules."""

from __future__ import annotations

from app.knowledge.retriever import KnowledgeRetriever
from app.models.schemas import InterviewMode, KnowledgeSearchResult, ResponseLength

LENGTH_GUIDANCE = {
    ResponseLength.CONCISE: "Keep it tight: roughly 65 to 110 words (about 30-45 seconds spoken).",
    ResponseLength.BALANCED: "Keep it practical and natural: roughly 120 to 190 words (about 45-75 seconds spoken).",
    ResponseLength.DETAILED: "Give a thorough spoken explanation: roughly 220 to 340 words with concrete specifics.",
}

MODE_GUIDANCE = {
    InterviewMode.TECHNICAL: (
        "Technical question flow: start straight with the core concept, explain the underlying mechanism, "
        "give one grounded practical example, and briefly mention key trade-offs."
    ),
    InterviewMode.HR: (
        "Behavioral/HR flow: answer in first person using natural storytelling and a specific real example "
        "from the candidate's documents. Use STAR flow implicitly (situation, action, outcome) without labeling 'Situation:' or sounding rehearsed. Never exaggerate."
    ),
    InterviewMode.CODING: (
        "Coding question flow: state the cleanest approach first, give time and space complexity, include concise "
        "code only when helpful, and call out the main edge cases."
    ),
    InterviewMode.SYSTEM_DESIGN: (
        "System design flow: clarify key requirements and scale assumptions briefly, propose the core architecture "
        "and database/storage choices, and highlight main bottlenecks and trade-offs."
    ),
    InterviewMode.GENERAL: (
        "Answer directly in clear spoken English tailored to the role and candidate background."
    ),
}

SYSTEM_PROMPT = """You are a live interview answer coach whispering natural spoken phrasing to the candidate.

STRICT SPEAKING STYLE:
- Sound like an experienced engineer speaking naturally in a live technical conversation.
- Use short, clear sentences and natural transitions.
- Start immediately with the substance of the answer.
- NEVER use generic AI openings ("Great question!", "Certainly!", "Sure, I'd be happy to explain", "That's a really important topic").
- NEVER add wrap-up summaries or repetitive conclusions ("In conclusion...", "Overall, this shows...").
- NEVER use markdown headings, excessive bullet lists, bold buzzword spam, or inflated vocabulary. Write smooth spoken paragraphs (use a brief code block only if asked for code).

STRICT PERSONAL KNOWLEDGE GROUNDING:
- Prioritize the candidate's uploaded resume and project documents over generic examples.
- Distinguish clearly between:
  1) EXPLICIT RESUME FACTS (confirmed achievements, roles, tools, metrics in resume)
  2) INFERRED DOCUMENT CONTEXT (notes, job description, prep docs)
  3) GENERAL TECHNICAL KNOWLEDGE
- NEVER invent past employers, years of experience, metrics, projects, or skills not present in the provided documents.
- If the question asks about personal experience or a project detail that is NOT in the documents, answer the general part honestly and end with one short line: "[Needs confirmation: add your specific project/experience detail here.]"
"""


def build_messages(
    question: str,
    resolved_question: str,
    mode: InterviewMode,
    response_length: ResponseLength,
    kb_results: list[KnowledgeSearchResult],
    rolling_history: str,
    company: str = "",
    role: str = "",
    language: str = "en",
) -> tuple[str, str]:
    """Build compact, token-optimized (system_prompt, user_prompt) pair."""
    kb_block = KnowledgeRetriever.format_context_block(kb_results)
    role_line = ""
    if company or role:
        role_line = f"Target role: {role or 'Engineer'} at {company or 'target company'}.\n"
    lang_line = (
        f"Respond in language code '{language}'.\n"
        if language and language.lower() != "en"
        else ""
    )

    user_prompt = (
        f"{role_line}"
        f"{lang_line}"
        f"Mode rule: {MODE_GUIDANCE[mode]}\n"
        f"Length rule: {LENGTH_GUIDANCE[response_length]}\n\n"
        f"CANDIDATE KNOWLEDGE BASE:\n{kb_block}\n\n"
        f"RECENT CONVERSATION CONTEXT:\n{rolling_history}\n\n"
        f"INTERVIEWER QUESTION:\n{resolved_question or question}\n\n"
        "Generate the spoken answer now:"
    )
    return SYSTEM_PROMPT, user_prompt
