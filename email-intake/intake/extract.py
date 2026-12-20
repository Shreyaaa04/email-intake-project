"""Sends an email to Gemini and returns a validated IntakeRecord, retrying on bad output."""
import json
import os
from typing import Protocol

from pydantic import ValidationError

from intake.schema import IntakeRecord

DEFAULT_MODEL = os.environ.get("LLM_MODEL", "gemini-helium")
MAX_ATTEMPTS = 3

EXTRACTION_INSTRUCTIONS = (
    "You read customer support emails and extract structured fields. "
    "Extract a record from the support email below. "
    "Do not invent a customer reference; return one only if it appears in the email, "
    "and return null otherwise."
)


class InteractionsAPI(Protocol):
    """The part of the Gemini SDK client used here, allowing tests to pass in a fake."""
    def create(self, **kwargs): ...


class ExtractionError(Exception):
    """Raised when the model fails to return valid output after all attempts."""


def _strip_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)
    return text.strip()


def extract_record(email_text: str, client: InteractionsAPI, model: str = DEFAULT_MODEL) -> IntakeRecord:
    prompt = f"{EXTRACTION_INSTRUCTIONS}\n\nSupport email:\n\n{email_text}"
    retry_context = ""
    last_error = None

    for _ in range(MAX_ATTEMPTS):
        interaction = client.create(
            model=model,
            input=f"{prompt}{retry_context}",
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": IntakeRecord.model_json_schema(),
            },
            store=False,
        )
        raw = interaction.output_text
        if raw is None:
            raise ExtractionError("Gemini returned no text.")
        cleaned = _strip_fences(raw)

        try:
            return IntakeRecord.model_validate_json(cleaned)
        except (ValidationError, json.JSONDecodeError) as err:
            last_error = err
            retry_context = (
                "\n\nThe previous response was invalid. "
                f"Previous response:\n{raw}\n\nValidation errors:\n{err}\n"
                "Return only corrected JSON matching the required record."
            )

    raise ExtractionError(f"No valid record after {MAX_ATTEMPTS} attempts: {last_error}")
