"""Offline tests: a fake client stands in for the model, so no API key or network is needed."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.cli import main
from intake.extract import MAX_ATTEMPTS, ExtractionError, extract_record  # noqa: E402
from intake.schema import IntakeRecord


class FakeInteractions:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    def create(self, **kwargs):
        self.requests.append(kwargs)
        return SimpleNamespace(output_text=self.replies.pop(0))


GOOD = (
    '{"category": "billing", "priority": "urgent", '
    '"summary": "Customer was charged twice and wants a refund.", '
    '"customer_reference": "AC-48213"}'
)

def test_record_accepts_valid_fields():
    rec = IntakeRecord(category="billing", priority="high", summary="  Refund request.  ")
    assert rec.summary == "Refund request."
    assert rec.customer_reference is None


def test_unknown_category_is_rejected():
    with pytest.raises(ValueError):
        IntakeRecord(category="refunds", priority="high", summary="x")


def test_summary_over_limit_is_rejected():
    with pytest.raises(ValueError):
        IntakeRecord(category="other", priority="low", summary="x" * 201)

def test_valid_reply_is_returned():
    client = FakeInteractions([GOOD])
    rec = extract_record("I was charged twice", client)
    assert rec.category == "billing"
    assert rec.customer_reference == "AC-48213"
    assert len(client.requests) == 1
    assert client.requests[0]["store"] is False
    assert client.requests[0]["response_format"]["mime_type"] == "application/json"


def test_null_customer_reference_is_accepted():
    reply = '{"category": "other", "priority": "low", "summary": "General question.", "customer_reference": null}'
    rec = extract_record("hello", FakeInteractions([reply]))
    assert rec.customer_reference is None


def test_fenced_json_is_accepted():
    client = FakeInteractions(["```json\n" + GOOD + "\n```"])
    assert extract_record("email", client).priority == "urgent"
    assert len(client.requests) == 1


def test_invalid_output_is_retried_with_the_error():
    bad = '{"category": "refunds", "priority": "high", "summary": "x", "customer_reference": null}'
    client = FakeInteractions([bad, GOOD])
    rec = extract_record("email", client)
    assert rec.category == "billing"
    assert len(client.requests) == 2
    assert "invalid" in client.requests[1]["input"]
    assert "category" in client.requests[1]["input"]


def test_non_json_reply_is_retried():
    client = FakeInteractions(["Sure, here it is:", GOOD])
    assert extract_record("email", client).customer_reference == "AC-48213"


def test_gives_up_after_max_attempts():
    client = FakeInteractions(["nope"] * MAX_ATTEMPTS)
    with pytest.raises(ExtractionError):
        extract_record("email", client)
    assert len(client.requests) == MAX_ATTEMPTS


def test_missing_model_text_raises_extraction_error():
    with pytest.raises(ExtractionError, match="Gemini returned no text"):
        extract_record("email", FakeInteractions([None]))
    

def test_cli_reports_missing_file(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    assert main(["extract", str(tmp_path / "missing.txt")]) == 1
    assert "Cannot read" in capsys.readouterr().err


def test_cli_rejects_empty_email(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    empty = tmp_path / "empty.txt"
    empty.write_text("   \n")
    assert main(["extract", str(empty)]) == 1
    assert "empty" in capsys.readouterr().err


def test_empty_email_sample_is_rejected(capsys):
    sample = Path(__file__).resolve().parents[1] / "samples" / "empty_email.txt"
    assert main(["extract", str(sample)]) == 1
    assert "The email is empty." in capsys.readouterr().err


def test_cli_requires_api_key(monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sample = Path(__file__).resolve().parents[1] / "samples" / "billing_email.txt"
    assert main(["extract", str(sample)]) == 1
    assert "GEMINI_API_KEY" in capsys.readouterr().err


def test_cli_outputs_validated_json(monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    client = SimpleNamespace(interactions=FakeInteractions([GOOD]))
    monkeypatch.setattr("intake.cli.genai.Client", lambda: client)
    sample = Path(__file__).resolve().parents[1] / "samples" / "billing_email.txt"

    assert main(["extract", str(sample)]) == 0
    assert json.loads(capsys.readouterr().out)["customer_reference"] == "AC-48213"
