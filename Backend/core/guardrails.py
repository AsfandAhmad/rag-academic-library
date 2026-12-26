"""Input checks, prompt-injection defence, upload validation, rate limits. Owner: agent D."""
from typing import Optional


def check_question(question: str) -> Optional[str]:
    """Polite refusal text if the question is an injection attempt, else None."""
    return None


def sanitize_passage(text: str) -> str:
    """Neutralise instructions inside PDF text before it reaches the generator or an extractive answer."""
    return text


def validate_upload(filename: str, data: bytes) -> str:
    """Return a safe display filename, or raise HTTPException(400/413)."""
    return filename


def rate_limit(bucket: str):
    """FastAPI dependency factory: Depends(rate_limit("ask"|"upload"|"login"|"register"))."""
    async def dependency():
        return None
    return dependency
