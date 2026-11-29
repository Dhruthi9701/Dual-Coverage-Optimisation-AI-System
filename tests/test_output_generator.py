from pathlib import Path

from src.agents import output_generator


def test_output_generators_use_dynamic_state(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(output_generator, "OUTPUT_DIR", tmp_path)
    state = {
        "mri_report": {
            "patient_name": "Test Patient",
            "patient_age": "40 Years",
            "study_date": "01-Jun-2024",
            "primary_diagnosis": "Meniscus Tear",
            "findings": ["Grade III tear."],
            "icd10_codes": ["S83.211A: Meniscus tear"],
        },
        "surgeon_estimate": {
            "patient_name": "Test Patient",
            "surgeon_name": "Dr. Test",
            "hospital_name": "Test Hospital",
            "estimate_date": "02-Jun-2024",
            "diagnosis": "Meniscus Tear",
            "procedures": [{"cpt_code": "29881", "description": "Meniscectomy", "amount_inr": 100000}],
            "total_surgical_amount_inr": 100000,
        },
        "pt_invoice": {
            "patient_name": "Test Spouse",
            "clinic_name": "Test PT",
            "invoice_date": "03-Jun-2024",
            "diagnosis_mentioned": "Back pain",
            "inferred_cpt_codes": ["97110: Therapeutic exercise"],
            "inferred_icd10_codes": ["M54.5: Low back pain"],
            "total_amount_inr": 10000,
            "payment_status": "unpaid",
        },
        "tool_calls": {
            "plan_a": {"policy_number": "POL-A", "subscriber_name": "Test Spouse"},
            "plan_b": {"policy_number": "POL-B", "subscriber_name": "Test Patient"},
        },
        "cob_results": {
            "aarav_surgery": {
                "payment_breakdown": {
                    "total_billed_inr": 100000,
                    "primary_pays_inr": 90000,
                    "secondary_pays_inr": 8000,
                    "patient_pays_inr": 2000,
                    "primary_coinsurance": "10%",
                }
            },
            "priya_pt": {
                "payment_breakdown": {
                    "total_billed_inr": 10000,
                    "primary_pays_inr": 8000,
                    "secondary_pays_inr": 1800,
                    "patient_pays_inr": 200,
                    "primary_coinsurance": "20%",
                }
            },
            "family_summary": {
                "total_billed_inr": 110000,
                "family_pays_inr": 2200,
                "total_savings_inr": 107800,
                "savings_percent": 98.0,
            },
        },
    }

    pdf_a = output_generator.generate_aarav_preauth(state)
    pdf_p = output_generator.generate_priya_preauth(state)
    chart = output_generator.generate_cost_flow_chart(state)
    brief = output_generator.generate_patient_briefing(state)

    assert pdf_a.exists() and pdf_a.stat().st_size > 0
    assert pdf_p.exists() and pdf_p.stat().st_size > 0
    assert chart.exists() and chart.stat().st_size > 0
    text = brief.read_text(encoding="utf-8")
    assert "Rs. 1,07,800" in text
    assert "python main.py" in text


def test_generate_cost_flow_chart_zero_totals(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(output_generator, "OUTPUT_DIR", tmp_path)
    chart = output_generator.generate_cost_flow_chart({"cob_results": {}})
    assert chart.exists() and chart.stat().st_size > 0


def test_run_output_generator_missing_state_raises(tmp_path: Path, monkeypatch):
    import pytest
    monkeypatch.setattr(output_generator, "STATE_PATH", tmp_path / "missing.json")
    with pytest.raises(FileNotFoundError):
        output_generator.run_output_generator()
