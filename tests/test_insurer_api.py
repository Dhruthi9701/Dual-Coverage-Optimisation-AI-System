import pytest

from src.tools.insurer_api import (
    call_tool,
    get_plan_details,
    request_pre_authorization,
    verify_coverage,
)


def test_get_plan_details_returns_expected_plan():
    plan = get_plan_details("Insurer1_PlanA")
    assert plan.insurer == "Insurer1"
    assert plan.coinsurance_percent == 20.0
    assert plan.deductible_remaining_inr == 0.0


def test_get_plan_details_unknown_raises():
    with pytest.raises(ValueError):
        get_plan_details("Unknown_Plan")


def test_verify_coverage_and_preauth_flags():
    cov = verify_coverage("Insurer2_PlanB", ["29888", "97110", "99999"])
    assert cov["covered"] == ["29888", "97110"]
    assert cov["not_covered"] == ["99999"]
    assert cov["requires_pre_auth"] == ["29888"]


def test_request_pre_authorization_approved_and_not_required():
    approved = request_pre_authorization(
        "Insurer2_PlanB", ["29888", "29881"], "Aarav Sen", ["S83.511A"]
    )
    assert approved.decision == "approved"
    assert approved.auth_number is not None

    not_req = request_pre_authorization(
        "Insurer1_PlanA", ["97110"], "Priya Sen", ["M54.5"]
    )
    assert not_req.decision == "not_required"


def test_call_tool_dispatcher_and_unknown_tool():
    res = call_tool("get_plan_details", plan_key="Insurer1_PlanA")
    assert isinstance(res, dict)
    assert res["policy_number"] == "PLA-2024-PS-00219"

    with pytest.raises(ValueError):
        call_tool("nonexistent_tool")


def test_verify_coverage_unknown_plan_raises():
    with pytest.raises(ValueError):
        verify_coverage("Bad_Plan", ["29888"])


def test_request_pre_authorization_unknown_plan_raises():
    with pytest.raises(ValueError):
        request_pre_authorization("Bad_Plan", ["29888"], "Aarav", ["S83.511A"])


def test_request_pre_authorization_denied_for_uncovered_cpt():
    res = request_pre_authorization(
        "Insurer2_PlanB", ["29888", "99999"], "Aarav Sen", ["S83.511A"]
    )
    assert res.decision == "denied"
    assert "99999" in res.denial_reason


def test_request_pre_authorization_preserves_condition_order():
    res = request_pre_authorization(
        "Insurer2_PlanB", ["29888", "29881"], "Aarav Sen", ["S83.511A"]
    )
    assert len(res.conditions) == len(set(res.conditions))
    assert res.conditions[0].startswith("MRI confirmation")


def test_plan_details_to_dict_contains_expected_keys():
    d = get_plan_details("Insurer2_PlanB").to_dict()
    assert d["policy_number"] == "PLB-2024-AS-00441"
    assert d["status"] == "active"
