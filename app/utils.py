import re
from typing import List, Dict


def load_faq_content(faq_path: str) -> List[str]:
    """Load FAQ content from file and return list of Q&A pairs"""
    with open(faq_path, "r", encoding="utf-8") as f:
        text = f.read()

    qa_pairs = re.split(r'Q:\s*', text)[1:]
    chunks = []

    for pair in qa_pairs:
        if 'A:' in pair:
            q, a = pair.split('A:', 1)
            chunks.append(f"Q: {q.strip()}\nA: {a.strip()}")

    return chunks


def clean_email_body(text: str) -> str:
    """Clean email body - remove signatures, quoted text, etc."""
    # Remove email signatures
    signature_patterns = [
        r'(?:^|[\r\n])(--[\r\n]|_+)',
        r'(?:Best regards|Thanks|Best|Cheers|Regards)(.*?)$'
    ]

    for pattern in signature_patterns:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE | re.MULTILINE)

    # Remove quoted text (> pattern)
    lines = text.split('\n')
    cleaned_lines = [
        line for line in lines if not line.strip().startswith('>')]

    return '\n'.join(cleaned_lines).strip()


def truncate_text(text: str, max_length: int = 100) -> str:
    """Truncate text with ellipsis"""
    if len(text) > max_length:
        return text[:max_length - 3] + "..."
    return text


def extract_keywords(text: str, max_words: int = 10) -> List[str]:
    """Extract important keywords from text"""
    # Remove common stop words
    stop_words = {
        'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
        'is', 'are', 'was', 'were', 'be', 'have', 'has', 'do', 'does', 'did'
    }

    words = re.findall(r'\b\w+\b', text.lower())
    keywords = [w for w in words if w not in stop_words and len(w) > 3]

    return list(set(keywords))[:max_words]


def clean_text(text):
    return text.strip().lower()
