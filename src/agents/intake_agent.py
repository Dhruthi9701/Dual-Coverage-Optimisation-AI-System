"""
DuCO-Agent | Intake Agent
State: INTAKE
Reads all 4 mock input files, extracts structured medical/billing data,
validates completeness, and saves state to data/state.json
"""

import os
import json
import base64
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from src.utils.helpers import (
    image_to_base64,
    parse_llm_json,
    save_state,
    to_number,
)

DATA_DIR   = Path("data/mock_inputs")
STATE_PATH = Path("data/state.json")

MODEL_NAME = "gemini-3.6-flash"
_client = None


def _get_gemini_client():
    """Lazily initialize the Gemini client so module import never fails."""
    global _client
    if _client is None:
        from google import genai

        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise EnvironmentError("GEMINI_API_KEY environment variable is not set.")
        _client = genai.Client(api_key=api_key)
    return _client


# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────

def read_text_file(path: Path) -> str:
    """Read a UTF-8 plain-text input file."""
    return path.read_text(encoding="utf-8")


def read_pdf_as_text(path: Path) -> str:
    """Extract all text from a PDF using PyMuPDF."""
    import pymupdf
    with pymupdf.open(str(path)) as doc:
        return "".join(page.get_text() for page in doc)


def ask_gemini(system_prompt: str, user_content: list) -> str:
    """Send a message to Gemini and return the text response.

    Accepts the content-block format: {"type": "text", ...} / {"type": "image", ...}.
    """
    for block in user_content:
        if block.get("type") not in ("text", "image"):
            raise ValueError(f"Unsupported content block type: {block.get('type')}")

    from google.genai import types

    parts = []
    for block in user_content:
        if block["type"] == "text":
            parts.append(block["text"])
        elif block["type"] == "image":
            src = block["source"]
            image_bytes = base64.standard_b64decode(src["data"])
            parts.append(types.Part.from_bytes(data=image_bytes, mime_type=src["media_type"]))

    client = _get_gemini_client()
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=parts,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",  # forces clean JSON, no markdown fences
        ),
    )
    return response.text


# ─────────────────────────────────────────────────────────────
# EXTRACTION FUNCTIONS (one per input file)
# ─────────────────────────────────────────────────────────────

def extract_user_query(path: Path) -> dict:
    """Parse the plain-text voice transcript."""
    print("  [INTAKE] Reading user_query.txt...")
    text = read_text_file(path)

    prompt = """You are a medical intake assistant.
Extract the following from this voice transcript and return ONLY a JSON object, no extra text:
{
  "patient_requesting": "<name>",
  "procedures_mentioned": ["<list>"],
  "insurers_mentioned": ["<list>"],
  "questions_asked": ["<list>"]
}"""

    result = ask_gemini(prompt, [{"type": "text", "text": text}])
    return parse_llm_json(result)


def extract_mri_report(path: Path) -> dict:
    """Parse the MRI PDF and extract clinical findings."""
    print("  [INTAKE] Reading aarav_mri_report.pdf...")
    text = read_pdf_as_text(path)

    prompt = """You are a clinical data extraction assistant.
Extract the following from this MRI radiology report and return ONLY a JSON object, no extra text:
{
  "patient_name": "<name>",
  "patient_age": "<age>",
  "study_date": "<date>",
  "primary_diagnosis": "<main diagnosis>",
  "findings": ["<finding 1>", "<finding 2>", "..."],
  "icd10_codes": ["<code: description>", "..."],
  "surgical_recommendation": "<yes/no and details>"
}"""

    result = ask_gemini(prompt, [{"type": "text", "text": text}])
    return parse_llm_json(result)


def extract_pt_invoice(path: Path) -> dict:
    """Extract billing info from the PT invoice image.
    Note: invoice has NO CPT codes — agent must infer them."""
    print("  [INTAKE] Reading priya_pt_invoice.png (vision)...")
    img_data, media_type = image_to_base64(path)

    prompt = """You are a medical billing assistant with expert knowledge of CPT codes.
Extract the following from this physical therapy invoice image and return ONLY a JSON object, no extra text.
IMPORTANT: The invoice does NOT list CPT codes. You must infer them from the service descriptions.
Only list services that are literally printed on the invoice — do not add common PT services
that aren't shown. CPT/ICD code inference for the services that ARE present is fine and expected;
inventing extra services is not.
For example:
  "Physical Therapy Evaluation" maps to CPT 97161
  "Therapeutic Exercise" maps to CPT 97110
  "Manual Therapy" maps to CPT 97140
  "Neuromuscular Re-education" maps to CPT 97112

Return:
{
  "patient_name": "<name>",
  "clinic_name": "<clinic>",
  "invoice_date": "<date>",
  "diagnosis_mentioned": "<diagnosis>",
  "services": ["<service description>", "..."],
  "inferred_cpt_codes": ["<CPT code: description>", "..."],
  "inferred_icd10_codes": ["<ICD-10 code: description>"],
  "total_amount_inr": <number>,
  "payment_status": "<paid/unpaid>",
  "cpt_inference_note": "Codes inferred by agent as invoice did not list them explicitly"
}"""

    result = ask_gemini(
        prompt,
        [{"type": "image", "source": {"type": "base64", "media_type": media_type, "data": img_data}}],
    )
    return parse_llm_json(result)


def extract_surgeon_estimate(path: Path) -> dict:
    """Extract CPT codes and costs from the surgeon billing estimate image."""
    print("  [INTAKE] Reading surgeon_estimate.jpg (vision)...")
    img_data, media_type = image_to_base64(path)

    prompt = """You are a surgical billing assistant.
Extract the following from this surgeon cost estimate image and return ONLY a JSON object, no extra text.
IMPORTANT: Only include procedures that are literally printed on the estimate. Do not add
typical/standard line items (e.g. anesthesia, implants) unless they are explicitly itemized
in the image — an empty or shorter "procedures" list is correct if that's all that's shown.
{
  "patient_name": "<name>",
  "surgeon_name": "<name>",
  "hospital_name": "<name>",
  "estimate_date": "<date>",
  "diagnosis": "<diagnosis>",
  "procedures": [
    {
      "cpt_code": "<code>",
      "description": "<description>",
      "icd10_code": "<code>",
      "amount_inr": <number>
    }
  ],
  "total_surgical_amount_inr": <number>,
  "pre_auth_required": <true/false>,
  "dual_coverage_noted": <true/false>
}"""

    result = ask_gemini(
        prompt,
        [{"type": "image", "source": {"type": "base64", "media_type": media_type, "data": img_data}}],
    )
    return parse_llm_json(result)


# ─────────────────────────────────────────────────────────────
# REFLECTION STATE
# ─────────────────────────────────────────────────────────────

def reflect_and_audit(state: dict, surgeon_image_path: Path) -> dict:
    """
    Agentic REFLECT state.
    Re-examines the assembled intake state instead of trusting each of the
    four extractions in isolation. Two checks:
      1. Patient identity — resolves who "I" is in the voice transcript by
         cross-referencing the clinical evidence (MRI patient), rather than
         trusting whichever name the transcript-only extraction happened to see.
      2. Re-grounding — re-sends the surgeon estimate image alongside its own
         earlier extraction and asks the model to remove any line item that
         isn't literally visible in the image, catching hallucinated entries.
    Corrections are applied to state AND logged in state["reflection_audit"]
    so the reasoning is auditable, not silently overwritten.
    """
    print("\n  [REFLECT] Cross-checking patient identity and re-grounding surgeon estimate...")

    img_data, media_type = image_to_base64(surgeon_image_path)

    system_prompt = """You are a senior medical-billing auditor agent. You are reviewing
output that was already extracted by an earlier AI step, and your job is to catch its
mistakes — do not assume it is correct.

TASK 1 — Patient identity check:
The user_query transcript is a first-person recording where the speaker refers to their own
upcoming procedure and another family member's bills. Cross-reference the procedures mentioned
in user_query against the clinical evidence (such as the MRI report and surgeon estimate) to
determine who the first-person speaker actually is.
If user_query.patient_requesting does not match, correct it and explain why in one sentence.

TASK 2 — Re-ground the surgeon estimate against the attached image:
Compare the extracted "procedures" list line-by-line against the image. Keep ONLY items that
are literally printed there. Remove anything inferred, templated, or invented — including
standard items like anesthesia or implants if they are not explicitly itemized in the image.

Return ONLY this JSON, no extra text:
{
  "corrected_patient_requesting": "<name>",
  "patient_correction_reason": "<one sentence, or empty string if no correction needed>",
  "validated_procedures": [<the procedures array, corrected>],
  "removed_hallucinated_items": ["<short description of anything removed>"],
  "audit_notes": ["<any other cross-document inconsistency found, if any>"]
}"""

    user_content = [
        {"type": "text", "text": f"FULL EXTRACTED STATE:\n{json.dumps(state, indent=2)}"},
        {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": img_data}},
    ]

    result = ask_gemini(system_prompt, user_content)
    audit = parse_llm_json(result)

    # --- Apply corrections (the agent acting on its own reflection) ---
    if audit.get("corrected_patient_requesting"):
        state["user_query"]["patient_requesting"] = audit["corrected_patient_requesting"]

    if audit.get("validated_procedures"):
        state["surgeon_estimate"]["procedures"] = audit["validated_procedures"]
        state["surgeon_estimate"]["total_surgical_amount_inr"] = sum(
            to_number(p.get("amount_inr", 0)) for p in audit["validated_procedures"]
        )

    state["reflection_audit"] = audit

    if audit.get("patient_correction_reason"):
        print(f"  [REFLECT] Patient identity corrected: {audit['patient_correction_reason']}")
    if audit.get("removed_hallucinated_items"):
        print(f"  [REFLECT] Removed {len(audit['removed_hallucinated_items'])} unverified line item(s)")
    if not audit.get("patient_correction_reason") and not audit.get("removed_hallucinated_items"):
        print("  [REFLECT] No corrections needed.")

    return state


# ─────────────────────────────────────────────────────────────
# VALIDATION LOOP
# ─────────────────────────────────────────────────────────────

def validate_extracted_state(state: dict) -> list[str]:
    """
    Agentic validation loop:
    Check that all required fields were successfully extracted.
    Returns a list of missing/invalid fields.
    """
    issues = []

    # Check MRI
    mri = state.get("mri_report", {})
    if not mri.get("primary_diagnosis"):
        issues.append("mri_report.primary_diagnosis is missing")
    if not mri.get("icd10_codes"):
        issues.append("mri_report.icd10_codes is missing")

    # Check PT invoice
    pt = state.get("pt_invoice", {})
    if not pt.get("inferred_cpt_codes"):
        issues.append("pt_invoice.inferred_cpt_codes — agent failed to infer CPT codes")
    if not pt.get("total_amount_inr"):
        issues.append("pt_invoice.total_amount_inr is missing")

    # Check surgeon estimate
    surg = state.get("surgeon_estimate", {})
    if not surg.get("procedures"):
        issues.append("surgeon_estimate.procedures is missing")
    if not surg.get("total_surgical_amount_inr"):
        issues.append("surgeon_estimate.total_surgical_amount_inr is missing")

    # Check query
    query = state.get("user_query", {})
    if not query.get("insurers_mentioned"):
        issues.append("user_query.insurers_mentioned is missing")

    return issues


# ─────────────────────────────────────────────────────────────
# MAIN INTAKE AGENT
# ─────────────────────────────────────────────────────────────

def run_intake_agent() -> dict:
    """Run concurrent extraction, self-reflection, and validation, saving state.json."""
    print("\n" + "="*50)
    print("DuCO-Agent | INTAKE STATE")
    print("="*50)

    # --- State transition: start ---
    state = {"agent_state": "INTAKE", "validation_status": "PENDING"}

    # --- Extract all 4 inputs concurrently ---
    with ThreadPoolExecutor(max_workers=4) as executor:
        fut_query = executor.submit(extract_user_query, DATA_DIR / "user_query.txt")
        fut_mri   = executor.submit(extract_mri_report, DATA_DIR / "aarav_mri_report.pdf")
        fut_pt    = executor.submit(extract_pt_invoice, DATA_DIR / "priya_pt_invoice.png")
        fut_surg  = executor.submit(extract_surgeon_estimate, DATA_DIR / "surgeon_estimate.jpg")

        state["user_query"]       = fut_query.result()
        state["mri_report"]       = fut_mri.result()
        state["pt_invoice"]       = fut_pt.result()
        state["surgeon_estimate"] = fut_surg.result()

    # --- State transition: reflection / self-audit ---
    state["agent_state"] = "REFLECTING"
    state = reflect_and_audit(state, DATA_DIR / "surgeon_estimate.jpg")

    # --- Validation loop ---
    print("\n  [VALIDATE] Running completeness check...")
    issues = validate_extracted_state(state)

    if issues:
        print(f"  [VALIDATE] WARNING — {len(issues)} issue(s) found:")
        for issue in issues:
            print(f"    - {issue}")
        state["validation_status"] = "INCOMPLETE"
        state["validation_issues"] = issues
    else:
        print("  [VALIDATE] All required fields extracted successfully.")
        state["validation_status"] = "COMPLETE"

    # --- State transition: ready for COB ---
    state["agent_state"] = "COB_READY" if state["validation_status"] == "COMPLETE" else "INTAKE_FAILED"

    # --- Save state ---
    save_state(state, STATE_PATH)

    print(f"\n  [STATE] Saved to {STATE_PATH}")
    print(f"  [STATE] Agent state → {state['agent_state']}")
    print("="*50 + "\n")

    return state


if __name__ == "__main__":
    result = run_intake_agent()
    print(json.dumps(result, indent=2, ensure_ascii=False))