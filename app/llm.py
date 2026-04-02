from groq import Groq
from app.config import GROQ_API_KEY
from app.logger_config import logger
import re

client = Groq(api_key=GROQ_API_KEY)

# Safety keywords that indicate uncertainty
UNCERTAINTY_KEYWORDS = [
    "not sure",
    "don't know",
    "cannot say",
    "unclear",
    "unsure",
    "uncertain",
    "might not",
    "assume",
    "guess",
    "not certain",
    "hard to say",
    "no information"
]


def has_uncertainty_indicators(text: str) -> bool:
    """Check if text contains uncertainty keywords"""
    text_lower = text.lower()
    return any(keyword in text_lower for keyword in UNCERTAINTY_KEYWORDS)


def validate_answer(answer: str, context: str) -> tuple[bool, str]:
    """
    Validate that answer is grounded in the provided context.
    Returns (is_valid, validation_reason)
    """

    # Check for uncertainty keywords
    if has_uncertainty_indicators(answer):
        return False, "Answer contains uncertainty indicators"

    # Check if answer is too short (likely not substantive)
    if len(answer.strip()) < 20:
        return False, "Answer too short - likely insufficient"

    # Check for common hallucination phrases
    hallucination_phrases = [
        "i cannot",
        "i don't have access",
        "i'm not able",
        "according to my knowledge",
        "in my experience"
    ]

    if any(phrase in answer.lower() for phrase in hallucination_phrases):
        return False, "Potential hallucination detected"

    return True, "Valid answer"


def generate_answer(query: str, context: str) -> tuple[str, str]:
    """
    Generate answer strictly from context using LLM.
    Returns (answer, confidence)
    """

    try:
        prompt = f"""You are a helpful support bot for Ascent TechFest 2026.
Answer ONLY based on the context provided below. If the context doesn't contain enough information to answer the question, clearly state "I am not sure about this question. A team member will help you shortly."

Keep your answer concise, friendly, and directly address the user's question.

CONTEXT:
{context}

USER QUESTION:
{query}

ANSWER:"""

        logger.debug(f"Generating answer for query: {query[:100]}")

        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,  # Lower temperature for more consistent answers
            max_tokens=500
        )

        answer = response.choices[0].message.content.strip()

        # Validate answer
        is_valid, validation_reason = validate_answer(answer, context)

        if not is_valid:
            logger.warning(f"Answer validation failed: {validation_reason}")
            confidence = "NO"
        elif has_uncertainty_indicators(answer):
            logger.info(f"Answer contains uncertainty indicators")
            confidence = "NO"
        else:
            logger.info(f"High confidence answer generated")
            confidence = "YES"

        return answer, confidence

    except Exception as e:
        logger.error(f"Error generating answer: {e}", exc_info=True)
        return "An error occurred while processing your request. Our team will review this.", "NO"
