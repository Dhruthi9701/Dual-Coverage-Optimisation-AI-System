from src.agents.intake_agent import validate_extracted_state


def test_validate_extracted_state_complete():
    valid_state = {
        "mri_report": {
            "primary_diagnosis": "Complete ACL tear",
            "icd10_codes": ["S83.511A: ACL tear"],
        },
        "pt_invoice": {
            "inferred_cpt_codes": ["97110: Therapeutic exercise"],
            "line_items": [{"inferred_cpt_code": "97110", "amount_inr": 30000}],
            "total_amount_inr": 30000,
        },
        "surgeon_estimate": {
            "procedures": [{"cpt_code": "29888", "amount_inr": 350000}],
            "total_surgical_amount_inr": 350000,
        },
        "user_query": {
            "insurers_mentioned": ["Insurer1", "Insurer2"],
        },
    }
    assert validate_extracted_state(valid_state) == []


def test_validate_extracted_state_flags_missing_fields():
    issues = validate_extracted_state({})
    assert len(issues) == 7


def test_validate_extracted_state_partial_issues():
    partial = {
        "mri_report": {"primary_diagnosis": "ACL tear"},
        "pt_invoice": {"total_amount_inr": 30000, "line_items": [{"inferred_cpt_code": "97110"}]},
        "surgeon_estimate": {"procedures": [{"cpt_code": "29888"}], "total_surgical_amount_inr": 350000},
        "user_query": {"insurers_mentioned": ["Insurer1"]},
    }
    issues = validate_extracted_state(partial)
    assert len(issues) == 1


def test_ask_gemini_rejects_unsupported_block_type():
    import pytest
    from src.agents.intake_agent import ask_gemini
    with pytest.raises(ValueError, match="Unsupported content block type"):
        ask_gemini("sys", [{"type": "audio", "source": {}}])
