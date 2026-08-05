import asyncio

from app.schemas import TranscriptRequest
from app.services.gemini import extract_constraints_with_fallback


def test_gemini_adapter_has_no_key_offline_fallback(monkeypatch):
    monkeypatch.delenv("FASAL_GEMINI_API_KEY", raising=False)
    result = asyncio.run(
        extract_constraints_with_fallback(
            TranscriptRequest(transcript="I have four quintals tomato near Kolar", language="en")
        )
    )
    assert result.quantity_quintal == 4
    assert result.extraction_method == "deterministic_schema_extractor"
