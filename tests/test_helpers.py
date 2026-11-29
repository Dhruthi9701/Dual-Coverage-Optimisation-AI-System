from pathlib import Path
import pytest

from src.utils.helpers import (
    format_inr,
    image_to_base64,
    load_state,
    parse_llm_json,
    save_state,
    strip_json_fences,
    to_number,
)


def test_to_number_handles_numbers_strings_and_none():
    assert to_number(350000) == 350000.0
    assert to_number(12.5) == 12.5
    assert to_number("Rs. 3,50,000") == 350000.0
    assert to_number("₹30,000") == 30000.0
    assert to_number(None) == 0.0
    assert to_number("") == 0.0
    assert to_number(True) == 0.0


def test_format_inr_indian_grouping_and_negatives():
    assert format_inr(500) == "Rs. 500"
    assert format_inr(30000) == "Rs. 30,000"
    assert format_inr(450000) == "Rs. 4,50,000"
    assert format_inr(1234567) == "Rs. 12,34,567"
    assert format_inr(-9000) == "-Rs. 9,000"


def test_strip_json_fences_and_parse_llm_json():
    fenced = '```json\n{"patient": "Aarav", "amount": 100}\n```'
    assert strip_json_fences(fenced) == '{"patient": "Aarav", "amount": 100}'
    assert parse_llm_json(fenced) == {"patient": "Aarav", "amount": 100}
    assert parse_llm_json('{"ok": true}') == {"ok": True}


def test_save_and_load_state_roundtrip(tmp_path: Path):
    state_file = tmp_path / "nested" / "state.json"
    payload = {"agent_state": "COB_READY", "amount": 450000}
    save_state(payload, state_file)
    assert load_state(state_file) == payload


def test_load_state_missing_raises(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load_state(tmp_path / "missing.json")


def test_image_to_base64(tmp_path: Path):
    img = tmp_path / "sample.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    encoded, media_type = image_to_base64(img)
    assert media_type == "image/png"
    assert isinstance(encoded, str) and len(encoded) > 0


def test_to_number_decimals_and_negative_strings():
    assert to_number("Rs. -1,250.50") == -1250.5
    assert to_number("0") == 0.0


def test_to_number_non_numeric_string_returns_zero():
    assert to_number("N/A") == 0.0
    assert to_number(False) == 0.0


def test_format_inr_zero_and_crores():
    assert format_inr(0) == "Rs. 0"
    assert format_inr(10000000) == "Rs. 1,00,00,000"


def test_parse_llm_json_plain_code_fence():
    fenced = '```\n{"status": "ok"}\n```'
    assert parse_llm_json(fenced) == {"status": "ok"}


def test_parse_llm_json_invalid_raises():
    import json
    with pytest.raises(json.JSONDecodeError):
        parse_llm_json("not valid json")


def test_image_to_base64_jpeg_extension(tmp_path: Path):
    img = tmp_path / "scan.jpg"
    img.write_bytes(b"\xff\xd8\xff")
    _, media_type = image_to_base64(img)
    assert media_type == "image/jpeg"
