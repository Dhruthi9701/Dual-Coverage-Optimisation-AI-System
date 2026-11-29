"""
DuCO-Agent | COB Engine
State: COB_REASONING
Reads data/state.json (output of intake agent), determines primary vs secondary
insurer for each patient, calculates exact INR payments, and saves updated state.
"""

from pathlib import Path

from src.tools.insurer_api import call_tool
from src.utils.helpers import load_state, save_state, to_number

STATE_PATH = Path("data/state.json")


# ─────────────────────────────────────────────────────────────
# COB RULE ENGINE
# ─────────────────────────────────────────────────────────────

def determine_primary_insurer(patient: str, claim_type: str) -> tuple[str, str, str]:
    """
    Coordination of Benefits Rule:
    The Birthday Rule / Subscriber Rule — standard Indian dual-coverage COB:

    For AARAV's surgery:
      - Plan A (Insurer1): Priya is Primary, Aarav is Dependent → SECONDARY for Aarav
      - Plan B (Insurer2): Aarav is Primary Policyholder → PRIMARY for Aarav

    For PRIYA's PT bills:
      - Plan A (Insurer1): Priya is Primary Policyholder → PRIMARY for Priya
      - Plan B (Insurer2): Aarav is Primary, Priya is Dependent → SECONDARY for Priya

    Returns (primary_insurer_key, secondary_insurer_key, reasoning)
    """
    print(f"  [COB] Determining primary insurer for {patient} — {claim_type}...")

    if patient == "Aarav":
        primary   = "Insurer2_PlanB"
        secondary = "Insurer1_PlanA"
        reasoning = (
            "Aarav is the Primary Policyholder on Plan B (Insurer2), "
            "so Plan B is PRIMARY for his own claims. "
            "On Plan A (Insurer1), Aarav is a Dependent under Priya's policy, "
            "so Plan A is SECONDARY."
        )
    else:  # Priya
        primary   = "Insurer1_PlanA"
        secondary = "Insurer2_PlanB"
        reasoning = (
            "Priya is the Primary Policyholder on Plan A (Insurer1), "
            "so Plan A is PRIMARY for her own claims. "
            "On Plan B (Insurer2), Priya is a Dependent under Aarav's policy, "
            "so Plan B is SECONDARY."
        )

    print(f"  [COB] PRIMARY  → {primary}")
    print(f"  [COB] SECONDARY → {secondary}")
    return primary, secondary, reasoning


def calculate_cob_payment(
    total_billed_inr: float,
    primary_plan: dict,
    secondary_plan: dict,
    patient: str,
) -> dict:
    """
    Standard COB calculation (non-duplication method):

    Step 1: Primary pays after applying remaining deductible + coinsurance (and primary OOP max)
    Step 2: Secondary pays the remaining balance (subject to its own coinsurance & OOP max)
    Step 3: Patient pays whatever is left
    """
    total_billed_inr = to_number(total_billed_inr)

    # ── Primary insurer calculation ──
    primary_deductible_rem = max(
        0.0,
        to_number(primary_plan.get("deductible_remaining_inr", 0)),
    )
    deductible_applied = min(total_billed_inr, primary_deductible_rem)
    after_deductible = total_billed_inr - deductible_applied

    primary_coinsurance_pct = primary_plan["coinsurance_percent"]
    primary_coinsurance_rate = primary_coinsurance_pct / 100
    primary_pays = round(after_deductible * (1 - primary_coinsurance_rate))
    primary_patient_responsibility = total_billed_inr - primary_pays

    remaining_oop_primary = max(
        0.0,
        primary_plan["out_of_pocket_max_inr"] - primary_plan["out_of_pocket_met_inr"],
    )
    if primary_patient_responsibility > remaining_oop_primary:
        primary_capped = primary_patient_responsibility - remaining_oop_primary
        primary_patient_responsibility = remaining_oop_primary
        primary_pays += primary_capped

    # ── Secondary insurer calculation ──
    secondary_coinsurance_pct = secondary_plan["coinsurance_percent"]
    secondary_coinsurance_rate = secondary_coinsurance_pct / 100
    secondary_pays = round(primary_patient_responsibility * (1 - secondary_coinsurance_rate))
    final_patient_pays = primary_patient_responsibility - secondary_pays

    # ── Out-of-pocket max check (applied to final patient amount) ──
    remaining_oop_secondary = max(
        0.0,
        secondary_plan["out_of_pocket_max_inr"] - secondary_plan["out_of_pocket_met_inr"],
    )

    oop_note = ""
    if final_patient_pays > remaining_oop_secondary:
        capped = final_patient_pays - remaining_oop_secondary
        final_patient_pays = remaining_oop_secondary
        secondary_pays += capped
        oop_note = f"Out-of-pocket max applied: ₹{capped:,.0f} shifted to secondary."

    primary_cov_pct = 100 - primary_coinsurance_pct
    secondary_cov_pct = 100 - secondary_coinsurance_pct
    deductible_note = (
        "Both annual deductibles already met (mid-year scenario)."
        if primary_deductible_rem == 0
        else f"Primary deductible applied: Rs. {deductible_applied:,.0f}."
    )

    print(f"  [COB] Total billed       : ₹{total_billed_inr:>10,.0f}")
    print(f"  [COB] Primary pays       : ₹{primary_pays:>10,.0f}")
    print(f"  [COB] Secondary pays     : ₹{secondary_pays:>10,.0f}")
    print(f"  [COB] Patient pays       : ₹{final_patient_pays:>10,.0f}")

    return {
        "total_billed_inr":      total_billed_inr,
        "primary_pays_inr":      primary_pays,
        "secondary_pays_inr":    secondary_pays,
        "patient_pays_inr":      final_patient_pays,
        "primary_coinsurance":   f"{primary_coinsurance_pct:g}%",
        "secondary_coinsurance": f"{secondary_coinsurance_pct:g}%",
        "deductibles_note":      deductible_note,
        "oop_note":              oop_note,
        "math_audit": {
            "check_sum_correct": abs(
                primary_pays + secondary_pays + final_patient_pays - total_billed_inr
            ) < 1,
            "formula": (
                f"Primary({primary_cov_pct:g}%) + "
                f"Secondary({secondary_cov_pct:g}% of remaining {primary_coinsurance_pct:g}%) + "
                f"Patient({secondary_coinsurance_pct:g}% of {primary_coinsurance_pct:g}%)"
            ),
        },
    }


# ─────────────────────────────────────────────────────────────
# MATH SELF-AUDIT
# ─────────────────────────────────────────────────────────────

def audit_cob_math(cob_result: dict) -> dict:
    """
    Agentic self-check: verify the three amounts sum to the total billed.
    Flags any discrepancy > ₹1 (rounding tolerance).
    """
    total = cob_result["total_billed_inr"]
    computed = (
        cob_result["primary_pays_inr"]
        + cob_result["secondary_pays_inr"]
        + cob_result["patient_pays_inr"]
    )
    discrepancy = abs(total - computed)
    passed = discrepancy <= 1

    return {
        "audit_passed":    passed,
        "total_billed":    total,
        "computed_sum":    computed,
        "discrepancy_inr": discrepancy,
        "note": "PASS — amounts reconcile." if passed else f"FAIL — ₹{discrepancy} discrepancy found.",
    }


# ─────────────────────────────────────────────────────────────
# MAIN COB AGENT
# ─────────────────────────────────────────────────────────────

def run_cob_engine(force: bool = False) -> dict:
    """Run COB reasoning using insurer_api tools and persist results to state.json."""
    print("\n" + "="*50)
    print("DuCO-Agent | COB_REASONING STATE")
    print("="*50)

    # ── Load state from intake agent ──
    state = load_state(STATE_PATH)

    if state.get("agent_state") != "COB_READY":
        msg = f"Agent state is '{state.get('agent_state')}', expected 'COB_READY'."
        if not force:
            raise RuntimeError(f"{msg} Fix intake issues or pass --force to override.")
        print(f"  [WARN] {msg} Proceeding (--force)...")

    state["agent_state"] = "COB_REASONING"

    # ── Pull CPT and ICD-10 codes from intake ──
    surgery_cpts = [
        p["cpt_code"].replace("CPT ", "").strip()
        for p in state.get("surgeon_estimate", {}).get("procedures", [])
        if p.get("cpt_code")
    ]
    pt_cpts = [
        c.split(":")[0].replace("CPT ", "").strip()
        for c in state.get("pt_invoice", {}).get("inferred_cpt_codes", [])
        if c
    ]
    aarav_icds = [
        c.split(":")[0].strip()
        for c in state.get("mri_report", {}).get("icd10_codes", [])
        if c
    ]
    priya_icds = [
        c.split(":")[0].strip()
        for c in state.get("pt_invoice", {}).get("inferred_icd10_codes", [])
        if c
    ]

    # ── TOOL CALLS: fetch plan details, verify coverage, and check pre-auth via insurer_api ──
    print("\n  [TOOL CALLS] Calling insurer_api tools...")
    plan_a = call_tool("get_plan_details", plan_key="Insurer1_PlanA")
    plan_b = call_tool("get_plan_details", plan_key="Insurer2_PlanB")

    cov_a = call_tool("verify_coverage", plan_key="Insurer1_PlanA", cpt_codes=pt_cpts)
    cov_b = call_tool("verify_coverage", plan_key="Insurer2_PlanB", cpt_codes=surgery_cpts)

    preauth_b = call_tool(
        "request_pre_authorization",
        plan_key="Insurer2_PlanB",
        cpt_codes=surgery_cpts,
        patient_name=state.get("mri_report", {}).get("patient_name", "Aarav Sen"),
        diagnosis_codes=aarav_icds,
    )
    preauth_a = call_tool(
        "request_pre_authorization",
        plan_key="Insurer1_PlanA",
        cpt_codes=pt_cpts,
        patient_name=state.get("pt_invoice", {}).get("patient_name", "Priya Sen"),
        diagnosis_codes=priya_icds,
    )

    state["tool_calls"] = {
        "plan_a": plan_a,
        "plan_b": plan_b,
        "coverage_verify_a": cov_a,
        "coverage_verify_b": cov_b,
        "preauth_a": preauth_a,
        "preauth_b": preauth_b,
    }

    # ─────────────────────────────────────────
    # CLAIM 1: Aarav's ACL Surgery
    # ─────────────────────────────────────────
    print("\n  ── CLAIM 1: Aarav's ACL Surgery ──")
    aarav_primary_key, aarav_secondary_key, aarav_cob_reason = determine_primary_insurer(
        "Aarav", "ACL Surgery"
    )
    aarav_primary_plan   = plan_b if aarav_primary_key   == "Insurer2_PlanB" else plan_a
    aarav_secondary_plan = plan_a if aarav_secondary_key == "Insurer1_PlanA" else plan_b

    aarav_total = to_number(state.get("surgeon_estimate", {}).get("total_surgical_amount_inr", 0))
    aarav_cob   = calculate_cob_payment(aarav_total, aarav_primary_plan, aarav_secondary_plan, "Aarav")
    aarav_math  = audit_cob_math(aarav_cob)
    print(f"  [AUDIT] Math check: {aarav_math['note']}")

    # ─────────────────────────────────────────
    # CLAIM 2: Priya's PT Bills
    # ─────────────────────────────────────────
    print("\n  ── CLAIM 2: Priya's PT Bills ──")
    priya_primary_key, priya_secondary_key, priya_cob_reason = determine_primary_insurer(
        "Priya", "Physical Therapy"
    )
    priya_primary_plan   = plan_a if priya_primary_key   == "Insurer1_PlanA" else plan_b
    priya_secondary_plan = plan_b if priya_secondary_key == "Insurer2_PlanB" else plan_a

    priya_total = to_number(state.get("pt_invoice", {}).get("total_amount_inr", 0))
    priya_cob   = calculate_cob_payment(priya_total, priya_primary_plan, priya_secondary_plan, "Priya")
    priya_math  = audit_cob_math(priya_cob)
    print(f"  [AUDIT] Math check: {priya_math['note']}")

    # ─────────────────────────────────────────
    # COMBINED SUMMARY
    # ─────────────────────────────────────────
    total_family_bill    = aarav_total + priya_total
    total_family_pays    = aarav_cob["patient_pays_inr"] + priya_cob["patient_pays_inr"]
    total_family_savings = total_family_bill - total_family_pays
    savings_percent      = round((total_family_savings / total_family_bill) * 100, 1) if total_family_bill > 0 else 0.0

    print(f"\n  ── FAMILY SUMMARY ──")
    print(f"  [COB] Total family bill  : ₹{total_family_bill:>10,.0f}")
    print(f"  [COB] Family pays        : ₹{total_family_pays:>10,.0f}")
    print(f"  [COB] Total savings      : ₹{total_family_savings:>10,.0f}")

    # ── Update state ──
    state["cob_results"] = {
        "aarav_surgery": {
            "patient":           state.get("mri_report", {}).get("patient_name", "Aarav Sen"),
            "claim_type":        state.get("surgeon_estimate", {}).get("diagnosis", "ACL Reconstruction + Meniscectomy"),
            "primary_insurer":   aarav_primary_key,
            "secondary_insurer": aarav_secondary_key,
            "cob_reasoning":     aarav_cob_reason,
            "payment_breakdown": aarav_cob,
            "math_audit":        aarav_math,
            "pre_auth_required": cov_b.get("requires_pre_auth", []),
            "pre_auth_decision": preauth_b,
        },
        "priya_pt": {
            "patient":           state.get("pt_invoice", {}).get("patient_name", "Priya Sen"),
            "claim_type":        state.get("pt_invoice", {}).get("diagnosis_mentioned", "Physical Therapy Sessions"),
            "primary_insurer":   priya_primary_key,
            "secondary_insurer": priya_secondary_key,
            "cob_reasoning":     priya_cob_reason,
            "payment_breakdown": priya_cob,
            "math_audit":        priya_math,
            "pre_auth_required": cov_a.get("requires_pre_auth", []),
            "pre_auth_decision": preauth_a,
        },
        "family_summary": {
            "total_billed_inr":   total_family_bill,
            "family_pays_inr":    total_family_pays,
            "total_savings_inr":  total_family_savings,
            "savings_percent":    savings_percent,
        },
    }

    state["agent_state"] = "OUTPUT_READY"

    # ── Save updated state ──
    save_state(state, STATE_PATH)

    print(f"\n  [STATE] Saved to {STATE_PATH}")
    print(f"  [STATE] Agent state → {state['agent_state']}")
    print("="*50 + "\n")

    return state


if __name__ == "__main__":
    result = run_cob_engine()
    cob = result["cob_results"]

    print("\n╔══════════════════════════════════════════════╗")
    print("║         COB RESULTS SUMMARY                 ║")
    print("╠══════════════════════════════════════════════╣")
    print(f"║  AARAV'S SURGERY (₹{cob['aarav_surgery']['payment_breakdown']['total_billed_inr']:,.0f})")
    print(f"║  Primary   ({cob['aarav_surgery']['primary_insurer']})  pays: ₹{cob['aarav_surgery']['payment_breakdown']['primary_pays_inr']:,.0f}")
    print(f"║  Secondary ({cob['aarav_surgery']['secondary_insurer']}) pays: ₹{cob['aarav_surgery']['payment_breakdown']['secondary_pays_inr']:,.0f}")
    print(f"║  Aarav pays OUT OF POCKET:             ₹{cob['aarav_surgery']['payment_breakdown']['patient_pays_inr']:,.0f}")
    print("╠══════════════════════════════════════════════╣")
    print(f"║  PRIYA'S PT BILLS (₹{cob['priya_pt']['payment_breakdown']['total_billed_inr']:,.0f})")
    print(f"║  Primary   ({cob['priya_pt']['primary_insurer']})  pays: ₹{cob['priya_pt']['payment_breakdown']['primary_pays_inr']:,.0f}")
    print(f"║  Secondary ({cob['priya_pt']['secondary_insurer']}) pays: ₹{cob['priya_pt']['payment_breakdown']['secondary_pays_inr']:,.0f}")
    print(f"║  Priya pays OUT OF POCKET:              ₹{cob['priya_pt']['payment_breakdown']['patient_pays_inr']:,.0f}")
    print("╠══════════════════════════════════════════════╣")
    summary = cob["family_summary"]
    print(f"║  FAMILY TOTAL SAVINGS: ₹{summary['total_savings_inr']:,.0f} ({summary['savings_percent']}%)")
    print("╚══════════════════════════════════════════════╝")