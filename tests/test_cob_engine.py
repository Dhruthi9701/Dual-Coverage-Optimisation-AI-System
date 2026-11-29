from src.engine.cob_engine import (
    audit_cob_math,
    calculate_cob_payment,
    determine_primary_insurer,
)
from src.tools.insurer_api import call_tool


def test_determine_primary_insurer_subscriber_rule():
    p, s, _ = determine_primary_insurer("Aarav", "ACL Surgery")
    assert (p, s) == ("Insurer2_PlanB", "Insurer1_PlanA")

    p2, s2, _ = determine_primary_insurer("Priya", "Physical Therapy")
    assert (p2, s2) == ("Insurer1_PlanA", "Insurer2_PlanB")


def test_calculate_cob_payment_standard_aarav_and_priya():
    plan_a = call_tool("get_plan_details", plan_key="Insurer1_PlanA")
    plan_b = call_tool("get_plan_details", plan_key="Insurer2_PlanB")

    aarav = calculate_cob_payment(450000, plan_b, plan_a, "Aarav")
    assert aarav["primary_pays_inr"] == 405000
    assert aarav["secondary_pays_inr"] == 36000
    assert aarav["patient_pays_inr"] == 9000
    assert "Primary pays 90%" in aarav["math_audit"]["formula"]
    assert audit_cob_math(aarav)["audit_passed"] is True

    priya = calculate_cob_payment(30000, plan_a, plan_b, "Priya")
    assert priya["primary_pays_inr"] == 24000
    assert priya["secondary_pays_inr"] == 5400
    assert priya["patient_pays_inr"] == 600
    assert "Primary pays 80%" in priya["math_audit"]["formula"]
    assert audit_cob_math(priya)["audit_passed"] is True


def test_calculate_cob_payment_with_unmet_deductible_and_oop_cap():
    primary = {
        "coinsurance_percent": 20.0,
        "deductible_remaining_inr": 5000.0,
        "out_of_pocket_max_inr": 100000.0,
        "out_of_pocket_met_inr": 0.0,
    }
    secondary = {
        "coinsurance_percent": 50.0,
        "out_of_pocket_max_inr": 1000.0,
        "out_of_pocket_met_inr": 0.0,
    }
    res = calculate_cob_payment(25000, primary, secondary, "Test")
    assert res["patient_pays_inr"] == 1000.0
    assert "Out-of-pocket max applied" in res["oop_note"]
    assert audit_cob_math(res)["audit_passed"] is True


def test_calculate_cob_payment_zero_billed():
    plan_a = call_tool("get_plan_details", plan_key="Insurer1_PlanA")
    plan_b = call_tool("get_plan_details", plan_key="Insurer2_PlanB")
    res = calculate_cob_payment(0, plan_b, plan_a, "Aarav")
    assert res["primary_pays_inr"] == 0
    assert res["secondary_pays_inr"] == 0
    assert res["patient_pays_inr"] == 0
    assert audit_cob_math(res)["audit_passed"] is True


def test_calculate_cob_payment_primary_oop_cap():
    primary = {
        "coinsurance_percent": 50.0,
        "deductible_remaining_inr": 0.0,
        "out_of_pocket_max_inr": 5000.0,
        "out_of_pocket_met_inr": 0.0,
    }
    secondary = {
        "coinsurance_percent": 20.0,
        "out_of_pocket_max_inr": 50000.0,
        "out_of_pocket_met_inr": 0.0,
    }
    res = calculate_cob_payment(20000, primary, secondary, "Test")
    assert res["primary_pays_inr"] == 15000
    assert audit_cob_math(res)["audit_passed"] is True


def test_audit_cob_math_detects_discrepancy():
    bad = {
        "total_billed_inr": 1000,
        "primary_pays_inr": 500,
        "secondary_pays_inr": 200,
        "patient_pays_inr": 100,
    }
    audit = audit_cob_math(bad)
    assert audit["audit_passed"] is False
    assert audit["discrepancy_inr"] == 200


def test_run_cob_engine_blocks_incomplete_state_without_force(tmp_path, monkeypatch):
    import pytest
    from src.engine import cob_engine
    from src.utils.helpers import save_state
    state_file = tmp_path / "state.json"
    save_state({"agent_state": "INTAKE_FAILED"}, state_file)
    monkeypatch.setattr(cob_engine, "STATE_PATH", state_file)
    with pytest.raises(RuntimeError):
        cob_engine.run_cob_engine(force=False)


def test_run_cob_engine_allows_incomplete_state_with_force(tmp_path, monkeypatch):
    from src.engine import cob_engine
    from src.utils.helpers import save_state
    state_file = tmp_path / "state.json"
    save_state({
        "agent_state": "INTAKE_FAILED",
        "surgeon_estimate": {"procedures": [], "total_surgical_amount_inr": 0},
        "pt_invoice": {"inferred_cpt_codes": [], "total_amount_inr": 0},
    }, state_file)
    monkeypatch.setattr(cob_engine, "STATE_PATH", state_file)
    res = cob_engine.run_cob_engine(force=True)
    assert res["agent_state"] == "OUTPUT_READY"
    assert res["cob_results"]["family_summary"]["savings_percent"] == 0.0
