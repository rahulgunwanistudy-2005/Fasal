from app.schemas import TranscriptRequest
from app.services.extractor import extract_constraints


def test_extracts_farmer_sentence_without_numeric_authority():
    result = extract_constraints(
        TranscriptRequest(
            transcript=(
                "I have four quintals of tomato near Kolar. I need money within three days. "
                "I can travel about 85 km."
            ),
            language="en",
        )
    )
    assert result.quantity_quintal == 4
    assert result.cash_deadline_days == 3
    assert result.max_distance_km == 85
    assert result.origin == "Kolar, Karnataka"
    assert result.extraction_method == "deterministic_schema_extractor"
    assert result.needs_confirmation == []


def test_html_like_input_is_sanitized_and_bounded_by_schema():
    result = extract_constraints(
        TranscriptRequest(transcript="<script>bad</script> I have 4 quintals tomato", language="en")
    )
    assert result.quantity_quintal == 4
