"""
DuCO-Agent | Output Generator
State: OUTPUT_READY -> DONE
Produces:
  1. outputs/aarav_preauth_letter.pdf
  2. outputs/priya_preauth_letter.pdf
  3. outputs/cost_flow_chart.png
  4. outputs/patient_briefing.txt
"""

from pathlib import Path
from datetime import date
from fpdf import FPDF
try:
    from fpdf import XPos, YPos
    _NEXT_LINE = {"new_x": XPos.LMARGIN, "new_y": YPos.NEXT}
except ImportError:
    _NEXT_LINE = {"ln": 1}
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.ticker

from src.utils.helpers import format_inr, load_state, save_state, to_number

STATE_PATH = Path("data/state.json")
OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


class LetterPDF(FPDF):
    def __init__(self, insurer_name: str) -> None:
        super().__init__()
        self.insurer_name = insurer_name
        self.set_margins(20, 48, 20)   # top=48 gives clear gap below the 26px header bar
        self.set_auto_page_break(auto=True, margin=18)

    def header(self) -> None:
        """Render the branded top banner on each PDF page."""
        self.set_fill_color(25, 55, 115)
        self.rect(0, 0, 210, 26, "F")  # taller bar so text sits comfortably inside it
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(255, 255, 255)
        self.set_xy(0, 7)
        self.cell(210, 12, "DuCO-Agent | Pre-Authorization Request",
                  **_NEXT_LINE, align="C")
        self.set_text_color(0, 0, 0)
        self.set_y(36)  # force cursor well below the blue bar

    def footer(self) -> None:
        """Render confidentiality notice and page number in the footer."""
        self.set_y(-14)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(130, 130, 130)
        self.cell(0, 8,
                  f"Confidential | {self.insurer_name} | Page {self.page_no()} | "
                  f"DuCO-Agent {date.today().strftime('%d %b %Y')}",
                  align="C")

    def section_title(self, title: str) -> None:
        """Render a shaded section header bar."""
        self.set_font("Helvetica", "B", 10)
        self.set_fill_color(220, 228, 248)
        self.set_text_color(25, 55, 115)
        self.cell(0, 7, f"  {title}",
                  **_NEXT_LINE, fill=True)
        self.set_text_color(0, 0, 0)
        self.ln(2)

    def kv(self, key: str, value: object) -> None:
        """Render a bold key followed by its value on a single line."""
        self.set_font("Helvetica", "B", 9)
        self.cell(55, 6, key)
        self.set_font("Helvetica", "", 9)
        self.cell(0, 6, str(value)[:80],
                  **_NEXT_LINE)

    def body(self, text: str) -> None:
        """Render wrapped paragraph text."""
        self.set_font("Helvetica", "", 9)
        self.multi_cell(0, 5, text)
        self.ln(2)


def generate_aarav_preauth(state: dict) -> Path:
    """Generate Aarav's surgical pre-authorization PDF from state."""
    print("  [OUTPUT] Generating Aarav pre-auth letter...")
    path = OUTPUT_DIR / "aarav_preauth_letter.pdf"
    mri  = state.get("mri_report", {})
    surg = state.get("surgeon_estimate", {})
    cob  = state.get("cob_results", {}).get("aarav_surgery", {})
    bd   = cob.get("payment_breakdown", {})
    tools = state.get("tool_calls", {})
    plan_a = tools.get("plan_a", {})
    plan_b = tools.get("plan_b", {})
    today = date.today().strftime("%d %B %Y")

    patient_name = mri.get("patient_name") or surg.get("patient_name", "Aarav Sen")
    patient_age  = mri.get("patient_age", "34 Years")
    study_date   = mri.get("study_date", "N/A")
    surgeon_name = surg.get("surgeon_name", "Dr. Kiran Rao")
    hospital     = surg.get("hospital_name", "Apollo Orthopaedic & Sports Medicine Centre, Navi Mumbai")
    primary_pol  = plan_b.get("policy_number", "PLB-2024-AS-00441")
    sec_sub      = plan_a.get("subscriber_name", "Priya Sen")
    icds         = mri.get("icd10_codes", [])
    primary_icd  = icds[0] if len(icds) > 0 else "S83.511A -- ACL tear, right knee"
    sec_icd      = icds[1] if len(icds) > 1 else "S83.211A -- Meniscus tear, right knee"

    pdf = LetterPDF("Insurer2 Plan B")
    pdf.add_page()

    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, f"Date: {today}", **_NEXT_LINE)
    pdf.cell(0, 5, f"Ref: PRE-AUTH/DUCO/{date.today().year}/ACL/001", **_NEXT_LINE)
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(0, 5, "To,", **_NEXT_LINE)
    pdf.set_font("Helvetica", "", 9)
    for line in ["The Pre-Authorization Dept.", "Insurer2 - Plan B (Corporate Health)", "Mumbai, Maharashtra"]:
        pdf.cell(0, 5, line, **_NEXT_LINE)
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(255, 243, 205)
    pdf.cell(0, 7, f"  Subject: Pre-Auth Request -- {surg.get('diagnosis', 'ACL Reconstruction + Meniscectomy')}",
             **_NEXT_LINE, fill=True)
    pdf.ln(3)

    pdf.section_title("1. PATIENT & POLICY DETAILS")
    # Extract patient details dynamically from state
    mri_patient = mri.get("patient_name")
    mri_age = mri.get("patient_age")
    if not mri_patient or not mri_age:
        raise ValueError("Missing required patient details from MRI report")

    primary_plan = state.get("plan_details", {}).get(cob.get("primary_insurer", "Insurer2_PlanB"), {})
    secondary_plan = state.get("plan_details", {}).get(cob.get("secondary_insurer", "Insurer1_PlanA"), {})
    primary_policy_no = primary_plan.get("policy_number", "PLB-2024-AS-00441")
    secondary_subscriber = secondary_plan.get("subscriber_name", "Priya Sen")
    
    for k, v in [
        ("Patient:", patient_name),
        ("Age:", patient_age),
        ("Policy No:", primary_pol),
        ("Plan:", "Plan B -- Insurer2  (Primary Policyholder)"),
        ("Secondary:", f"Plan A -- Insurer1  (Dependent under {sec_sub})"),
    ]:
        pdf.kv(k, v)

    pdf.ln(2)

    pdf.section_title("2. CLINICAL JUSTIFICATION")
    diag = mri.get("primary_diagnosis", "Complete ACL tear, Right Knee")
    findings = mri.get("findings", [])
    for k, v in [
        ("Primary Dx:", diag[:70]),
        ("Primary ICD-10:", primary_icd[:70]),
        ("Secondary ICD-10:", sec_icd[:70]),
        ("MRI Date:", study_date),
    ]:
        pdf.kv(k, v)

    pdf.ln(2)
    summary_text = (
        " ".join(findings[:2])
        if findings
        else "MRI confirms complete ACL tear and medial meniscus tear. Surgical intervention is medically necessary."
    )
    pdf.body(summary_text)

    pdf.section_title("3. PROPOSED PROCEDURES")
    procedures = surg.get("procedures") or []
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(200, 212, 240)
    pdf.cell(32, 6, "CPT Code", fill=True, border=1)
    pdf.cell(100, 6, "Description", fill=True, border=1)
    pdf.cell(0, 6, "Amount (Rs.)", fill=True, border=1,
             **_NEXT_LINE)
    pdf.set_font("Helvetica", "", 9)
    for p in procedures:
        raw_amt = p.get("amount_inr", 0)
        amt = to_number(raw_amt)
        amt_str = "Included" if isinstance(raw_amt, str) and "included" in raw_amt.lower() else f"{amt:,.0f}"
        pdf.cell(32, 6, str(p.get("cpt_code", ""))[:12], border=1)
        pdf.cell(100, 6, str(p.get("description", ""))[:55], border=1)
        pdf.cell(0, 6, amt_str, border=1, align="R",
                 **_NEXT_LINE)
    total_surg = to_number(surg.get("total_surgical_amount_inr", 0))
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(132, 6, "TOTAL SURGICAL ESTIMATE", border=1, fill=True)
    pdf.cell(0, 6, f"{total_surg:,.0f}", border=1, fill=True, align="R",
             **_NEXT_LINE)
    pdf.ln(3)

    pdf.section_title("4. TREATING PHYSICIAN & FACILITY")
    surgeon_name = surg.get("surgeon_name")
    hospital_name = surg.get("hospital_name")
    if not surgeon_name or not hospital_name:
        raise ValueError("Missing surgeon/hospital details from surgeon estimate")

    
    for k, v in [
        ("Surgeon:", surgeon_name),
        ("Facility:", hospital),
        ("Estimate Date:", surg.get("estimate_date", "N/A")),
    ]:
        pdf.kv(k, v)

    pdf.ln(2)

    pdf.section_title("5. DUAL COVERAGE -- COB NOTICE")
    pdf.body(
        f"Plan B (Insurer2) is PRIMARY as {patient_name} is the Primary Policyholder.\n"
        f"Plan A (Insurer1) is SECONDARY.\n\n"
        f"  Plan B (Primary) pays  : Rs. {bd.get('primary_pays_inr', 0):,.0f}\n"
        f"  Plan A (Secondary) pays: Rs. {bd.get('secondary_pays_inr', 0):,.0f}\n"
        f"  Patient out-of-pocket  : Rs. {bd.get('patient_pays_inr', 0):,.0f}"
    )

    pdf.section_title("6. DECLARATION")
    pdf.body(
        "I confirm the above information is accurate and the procedure is medically necessary. "
        "Clinical documentation (MRI report, surgeon estimate) is attached. "
        "Kindly approve pre-authorization to avoid delay in surgical care."
    )
    pdf.ln(6)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(80, 5, surgeon_name)
    pdf.cell(0, 5, patient_name, **_NEXT_LINE)
    pdf.set_font("Helvetica", "", 8)
    pdf.cell(80, 5, "Treating Surgeon")
    pdf.cell(0, 5, "Policyholder -- Plan B", **_NEXT_LINE)

    pdf.output(str(path))
    print(f"  [OUTPUT] Saved -> {path}")
    return path


def generate_priya_preauth(state: dict) -> Path:
    """Generate Priya's physical therapy claim PDF from state."""
    print("  [OUTPUT] Generating Priya pre-auth letter...")
    path = OUTPUT_DIR / "priya_preauth_letter.pdf"
    pt   = state.get("pt_invoice", {})
    cob  = state.get("cob_results", {}).get("priya_pt", {})
    bd   = cob.get("payment_breakdown", {})
    tools = state.get("tool_calls", {})
    plan_a = tools.get("plan_a", {})
    plan_b = tools.get("plan_b", {})
    today = date.today().strftime("%d %B %Y")

    patient_name = pt.get("patient_name", "Priya Sen")
    clinic_name  = pt.get("clinic_name", "CureMotion Physiotherapy Clinic")
    invoice_date = pt.get("invoice_date", "N/A")
    diagnosis    = pt.get("diagnosis_mentioned", "Chronic Low Back Pain -- Lumbar Region")
    icds         = pt.get("inferred_icd10_codes", [])
    icd_str      = icds[0] if icds else "M54.5 -- Low back pain"
    primary_pol  = plan_a.get("policy_number", "PLA-2024-PS-00219")
    sec_sub      = plan_b.get("subscriber_name", "Aarav Sen")
    total_pt     = to_number(pt.get("total_amount_inr", 0))

    pdf = LetterPDF("Insurer1 Plan A")
    pdf.add_page()

    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, f"Date: {today}", **_NEXT_LINE)
    pdf.cell(0, 5, f"Ref: PRE-AUTH/DUCO/{date.today().year}/PT/002", **_NEXT_LINE)
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(0, 5, "To,", **_NEXT_LINE)
    pdf.set_font("Helvetica", "", 9)
    for line in ["The Claims & Pre-Auth Dept.", "Insurer1 - Plan A (Corporate Health)", "Mumbai, Maharashtra"]:
        pdf.cell(0, 5, line, **_NEXT_LINE)
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(255, 243, 205)
    pdf.cell(0, 7, f"  Subject: Claim Submission -- Physical Therapy ({diagnosis[:45]})",
             **_NEXT_LINE, fill=True)
    pdf.ln(3)

    pdf.section_title("1. PATIENT & POLICY DETAILS")
    # Extract patient details dynamically from state
    pt_patient = pt.get("patient_name")
    if not pt_patient:
        raise ValueError("Missing required patient name from PT invoice")

    primary_plan = state.get("plan_details", {}).get(cob.get("primary_insurer", "Insurer1_PlanA"), {})
    secondary_plan = state.get("plan_details", {}).get(cob.get("secondary_insurer", "Insurer2_PlanB"), {})
    primary_policy_no = primary_plan.get("policy_number", "PLA-2024-PS-00219")
    secondary_subscriber = secondary_plan.get("subscriber_name", "Aarav Sen")
    
    for k, v in [
        ("Patient:", patient_name),
        ("Policy No:", primary_pol),
        ("Plan:", "Plan A -- Insurer1  (Primary Policyholder)"),
        ("Secondary:", f"Plan B -- Insurer2  (Dependent under {sec_sub})"),
        ("Status:", str(pt.get("payment_status", "unpaid")).capitalize()),
    ]:
        pdf.kv(k, v)
    pdf.ln(2)


    pdf.section_title("2. CLINICAL JUSTIFICATION")
    diagnosis = pt.get("diagnosis_mentioned", "Chronic Low Back Pain -- Lumbar Region")
    icd_codes = pt.get("inferred_icd10_codes", [])
    icd_str = icd_codes[0] if icd_codes else "M54.5 -- Low back pain"
    referring_doctor = pt.get("referring_doctor")
    clinic_name = pt.get("clinic_name", "CureMotion Physiotherapy Clinic")
    line_items = pt.get("line_items", [])
    if line_items:
        dates = [item.get("date") for item in line_items if item.get("date")]
        service_period = f"{dates[0]} -- {dates[-1]}  ({len(line_items)} sessions)" if dates else invoice_date
    else:
        service_period = invoice_date

    details_rows = [
        ("Diagnosis:", str(diagnosis)[:70]),
        ("ICD-10:", str(icd_str)[:70]),
        ("Clinic:", str(clinic_name)[:70]),
        ("Period / Date:", str(service_period)[:70]),
    ]
    if referring_doctor:
        details_rows.insert(2, ("Referring Dr:", str(referring_doctor)[:70]))

    for k, v in details_rows:
        pdf.kv(k, v)
    pdf.ln(2)

    pdf.body(
        f"{patient_name} presented with {diagnosis.lower()}. "
        "A structured physiotherapy course was delivered covering functional evaluation, "
        "therapeutic exercise, manual therapy, and neuromuscular re-education."
    )

    pdf.section_title("3. SERVICES & CPT CODES (Agent-Inferred)")
    pdf.body(pt.get("cpt_inference_note", "Original invoice had no CPT codes. Codes below inferred by DuCO-Agent."))
    cpts = pt.get("inferred_cpt_codes", [])
    if line_items:
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_fill_color(200, 212, 240)
        pdf.cell(28, 6, "CPT", fill=True, border=1)
        pdf.cell(100, 6, "Service", fill=True, border=1)
        pdf.cell(15, 6, "Units", fill=True, border=1)
        pdf.cell(0, 6, "Rs.", fill=True, border=1, **_NEXT_LINE)
        pdf.set_font("Helvetica", "", 9)
        for item in line_items:
            pdf.cell(28, 6, str(item.get("cpt_code", ""))[:12], border=1)
            pdf.cell(100, 6, str(item.get("description", ""))[:50], border=1)
            pdf.cell(15, 6, str(item.get("units", "1")), border=1, align="C")
            pdf.cell(0, 6, f"{to_number(item.get('amount_inr', 0)):,.0f}", border=1, align="R", **_NEXT_LINE)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(143, 6, "TOTAL INVOICED AMOUNT", border=1, fill=True)
        pdf.cell(0, 6, f"{total_pt:,.0f}", border=1, fill=True, align="R", **_NEXT_LINE)
    else:
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_fill_color(200, 212, 240)
        pdf.cell(32, 6, "CPT Code", fill=True, border=1)
        pdf.cell(0, 6, "Inferred Service Description", fill=True, border=1, **_NEXT_LINE)
        pdf.set_font("Helvetica", "", 9)
        for entry in cpts:
            code, _, desc = str(entry).partition(":")
            pdf.cell(32, 6, code.strip()[:12], border=1)
            pdf.cell(0, 6, (desc or code).strip()[:75], border=1, **_NEXT_LINE)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(132, 6, "TOTAL INVOICED AMOUNT", border=1, fill=True)
        pdf.cell(0, 6, f"{total_pt:,.0f}", border=1, fill=True, align="R", **_NEXT_LINE)
    pdf.ln(3)

    pdf.section_title("4. DUAL COVERAGE -- COB NOTICE")
    pdf.body(
        f"Plan A (Insurer1) is PRIMARY as {patient_name} is the Primary Policyholder.\n"
        f"Plan B (Insurer2) is SECONDARY.\n\n"
        f"  Plan A (Primary) pays  : Rs. {bd.get('primary_pays_inr', 0):,.0f}\n"
        f"  Plan B (Secondary) pays: Rs. {bd.get('secondary_pays_inr', 0):,.0f}\n"
        f"  Patient out-of-pocket  : Rs. {bd.get('patient_pays_inr', 0):,.0f}"
    )

    pdf.section_title("5. DECLARATION")
    pdf.body(
        "I confirm the treatment was medically necessary and all information is accurate. "
        "Please process under Plan A and coordinate with Insurer2 for secondary claim."
    )
    pdf.ln(6)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(80, 5, clinic_name[:40])
    pdf.cell(0, 5, patient_name, **_NEXT_LINE)
    pdf.set_font("Helvetica", "", 8)
    pdf.cell(80, 5, "Treating Physiotherapy Clinic")
    pdf.cell(0, 5, "Policyholder -- Plan A", **_NEXT_LINE)

    pdf.output(str(path))
    print(f"  [OUTPUT] Saved -> {path}")
    return path


def generate_cost_flow_chart(state: dict) -> Path:
    """Generate the dual-coverage cost breakdown bar chart PNG."""
    print("  [OUTPUT] Generating cost flow chart...")
    path = OUTPUT_DIR / "cost_flow_chart.png"
    cob  = state.get("cob_results", {})
    a    = cob.get("aarav_surgery", {}).get("payment_breakdown", {})
    p    = cob.get("priya_pt",      {}).get("payment_breakdown", {})
    fam  = cob.get("family_summary", {})

    a_vals = [a.get("total_billed_inr",450000), a.get("primary_pays_inr",405000),
              a.get("secondary_pays_inr",36000), a.get("patient_pays_inr",9000)]
    p_vals = [p.get("total_billed_inr",30000),  p.get("primary_pays_inr",24000),
              p.get("secondary_pays_inr",5400),  p.get("patient_pays_inr",600)]

    a_labs = ["Total\nBilled","Plan B\n(Primary)","Plan A\n(Secondary)","Aarav\nPays"]
    p_labs = ["Total\nBilled","Plan A\n(Primary)","Plan B\n(Secondary)","Priya\nPays"]
    cols   = ["#3A5FC8","#27AE60","#F39C12","#E74C3C"]

    fig, axes = plt.subplots(1, 2, figsize=(15, 6))
    fig.patch.set_facecolor("#F4F6FB")
    fig.suptitle("DuCO-Agent -- Coordination of Benefits: Cost Flow",
                 fontsize=15, fontweight="bold", color="#19376C", y=0.97)

    for ax, vals, labs, title in [
        (axes[0], a_vals, a_labs, f"Aarav Sen -- ACL Surgery ({format_inr(a_vals[0])})"),
        (axes[1], p_vals, p_labs, f"Priya Sen -- Physical Therapy ({format_inr(p_vals[0])})"),
    ]:
        ymax = max(vals) * 1.15 if max(vals) > 0 else 1000
        ax.set_facecolor("#FAFBFD")
        bars = ax.bar(labs, vals, color=cols, width=0.5, edgecolor="white", linewidth=1.5, zorder=3)
        for bar, val in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + ymax*0.015,
                    f"Rs.{val:,.0f}", ha="center", va="bottom", fontsize=9, fontweight="bold")
        total = vals[0]
        for bar, val in zip(bars[1:], vals[1:]):
            pct = round(val/total*100, 1) if total > 0 else 0.0
            if bar.get_height() > ymax*0.04:
                ax.text(bar.get_x() + bar.get_width()/2, bar.get_height()/2,
                        f"{pct}%", ha="center", va="center", fontsize=9,
                        color="white", fontweight="bold")
        ax.set_title(title, fontsize=11, fontweight="bold", color="#19376C", pad=10)
        ax.set_ylim(0, ymax*1.18)
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"Rs.{x:,.0f}"))
        ax.set_ylabel("Amount (INR)", fontsize=9, color="#555")
        ax.tick_params(axis="x", labelsize=8)
        ax.tick_params(axis="y", labelsize=8)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)

    legend_items = [
        mpatches.Patch(color="#3A5FC8", label="Total Billed"),
        mpatches.Patch(color="#27AE60", label="Primary Insurer Pays"),
        mpatches.Patch(color="#F39C12", label="Secondary Insurer Pays"),
        mpatches.Patch(color="#E74C3C", label="Patient Out-of-Pocket"),
    ]
    fig.legend(handles=legend_items, loc="lower center", ncol=4,
               fontsize=9, frameon=True, bbox_to_anchor=(0.5, 0.01))

    summary = (
        f"Family Total Billed: Rs.{fam.get('total_billed_inr',480000):,.0f}  |  "
        f"Family Pays: Rs.{fam.get('family_pays_inr',9600):,.0f}  |  "
        f"Savings via Dual Coverage: Rs.{fam.get('total_savings_inr',470400):,.0f} "
        f"({fam.get('savings_percent',98.0)}%)"
    )
    fig.text(0.5, 0.07, summary, ha="center", fontsize=9, color="#19376C", fontweight="bold",
             bbox=dict(boxstyle="round,pad=0.4", facecolor="#E8EDF8", edgecolor="#19376C", alpha=0.8))

    plt.tight_layout(rect=[0, 0.12, 1, 0.94])
    plt.savefig(str(path), dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close()
    print(f"  [OUTPUT] Saved -> {path}")
    return path


def generate_patient_briefing(state: dict) -> Path:
    """Generate a plain-language text briefing for the patients."""
    print("  [OUTPUT] Generating patient briefing...")
    path = OUTPUT_DIR / "patient_briefing.txt"
    cob  = state.get("cob_results", {})
    a    = cob.get("aarav_surgery", {}).get("payment_breakdown", {})
    p    = cob.get("priya_pt",      {}).get("payment_breakdown", {})
    fam  = cob.get("family_summary", {})

    a_billed = to_number(a.get("total_billed_inr", 0))
    a_primary_coins = to_number(a.get("primary_coinsurance", 10))
    a_primary_cov = 100 - a_primary_coins
    a_single_oop = to_number(
        a.get("counterfactual_single_plan_oop", a_billed - to_number(a.get("primary_pays_inr", 0)))
    )
    aarav_savings = to_number(
        a.get("dual_coverage_savings_inr", a_single_oop - to_number(a.get("patient_pays_inr", 0)))
    )

    p_billed = to_number(p.get("total_billed_inr", 0))
    p_primary_coins = to_number(p.get("primary_coinsurance", 20))
    p_primary_cov = 100 - p_primary_coins
    priya_single_oop = to_number(
        p.get("counterfactual_single_plan_oop", p_billed - to_number(p.get("primary_pays_inr", 0)))
    )
    priya_savings = to_number(
        p.get("dual_coverage_savings_inr", priya_single_oop - to_number(p.get("patient_pays_inr", 0)))
    )

    text = f"""
DuCO-AGENT -- YOUR INSURANCE SUMMARY
Plain Language Briefing for Aarav & Priya Sen
Generated: {date.today().strftime('%d %B %Y')}
==========================================================

Hi Aarav and Priya,

Here is a simple breakdown of what your dual insurance means
for your current medical bills. No jargon, just the numbers.

----------------------------------------------------------
AARAV'S KNEE SURGERY (ACL + Meniscectomy)
----------------------------------------------------------
Total surgeon bill          : {format_inr(a_billed)}

Your own policy (Plan B / Insurer2) pays FIRST:
  Plan B pays               : {format_inr(a.get('primary_pays_inr', 0))}  ({a_primary_cov:g}%)
  Plan A picks up the rest  : {format_inr(a.get('secondary_pays_inr', 0))}

AARAV, YOU PAY              : {format_inr(a.get('patient_pays_inr', 0))}  ONLY!

Without dual cover you would have paid {format_inr(a_single_oop)}.
With both plans: just {format_inr(a.get('patient_pays_inr', 0))}.
Dual coverage saves you    : {format_inr(aarav_savings)} on this claim!

ACTION REQUIRED:
  Submit aarav_preauth_letter.pdf to Insurer2 (Plan B) NOW.
  Get approval BEFORE surgery. No approval = risk of rejection.

----------------------------------------------------------
PRIYA'S PHYSIOTHERAPY BILL
----------------------------------------------------------
Total clinic bill           : {format_inr(p_billed)}

Your own policy (Plan A / Insurer1) pays FIRST:
  Plan A pays               : {format_inr(p.get('primary_pays_inr', 0))}  ({p_primary_cov:g}%)
  Plan B picks up the rest  : {format_inr(p.get('secondary_pays_inr', 0))}

PRIYA, YOU PAY              : {format_inr(p.get('patient_pays_inr', 0))}  ONLY!

Without dual cover you would have paid {format_inr(priya_single_oop)}.
With both plans: just {format_inr(p.get('patient_pays_inr', 0))}.
Dual coverage saves you    : {format_inr(priya_savings)} on this claim!

ACTION REQUIRED:
  Submit priya_preauth_letter.pdf + original invoice to Insurer1 (Plan A).

----------------------------------------------------------
FAMILY TOTAL
----------------------------------------------------------
Total medical bills         : {format_inr(fam.get('total_billed_inr', 0))}
Your family actually pays   : {format_inr(fam.get('family_pays_inr', 0))}
Money SAVED via dual cover  : {format_inr(fam.get('total_savings_inr', 0))}
                              ({fam.get('savings_percent', 0)}% savings!)

----------------------------------------------------------
NEXT STEPS (in order)
----------------------------------------------------------
1. Submit aarav_preauth_letter.pdf to Insurer2 (Plan B) immediately.
2. Wait for approval (3-5 working days).
3. Schedule Aarav's surgery ONLY after approval is received.
4. Submit priya_preauth_letter.pdf + original invoice to Insurer1 (Plan A).
5. After Plan A settles, submit remaining balance claim to Insurer2.

----------------------------------------------------------
Generated by DuCO-Agent | {date.today().strftime('%d %B %Y')}
Re-run anytime: python main.py
----------------------------------------------------------
"""
    path.write_text(text.strip(), encoding="utf-8")
    print(f"  [OUTPUT] Saved -> {path}")
    return path

def generate_patient_audio_briefing(state: dict):
    """Generate audio briefing from text briefing (offline TTS)."""
    print("  [OUTPUT] Generating patient audio briefing...")
    
    text_path = OUTPUT_DIR / "patient_briefing.txt"
    if not text_path.exists():
        raise FileNotFoundError("patient_briefing.txt must be generated first")
    
    briefing_text = text_path.read_text(encoding="utf-8")
    
    # Remove header decorations and focus on patient-friendly content
    lines = briefing_text.split('\n')
    start_idx = 0
    for i, line in enumerate(lines):
        if 'Hi Aarav and Priya' in line:
            start_idx = i
            break
    
    audio_text = '\n'.join(lines[start_idx:])
    
    # Generate speech using offline TTS
    audio_path = OUTPUT_DIR / "patient_briefing.mp3"
    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.setProperty('rate', 150)  # Speed of speech
        engine.setProperty('volume', 1.0)  # Volume (0.0 to 1.0)
        engine.save_to_file(audio_text, str(audio_path))
        engine.runAndWait()
        print(f"  [OUTPUT] Saved -> {audio_path}")
    except Exception as e:
        # Graceful fallback if TTS fails
        print(f"  [OUTPUT] Audio generation skipped (error: {type(e).__name__})")
        print(f"  [OUTPUT] Text briefing available at: {text_path}")
        return None
    
    return audio_path


def run_output_generator() -> None:
    """Load COB-ready state and generate all four output artifacts."""
    print("\n" + "="*50)
    print("DuCO-Agent | OUTPUT STATE")
    print("="*50)

    state = load_state(STATE_PATH)

    state["agent_state"] = "GENERATING_OUTPUTS"

    letter_a = generate_aarav_preauth(state)
    letter_p = generate_priya_preauth(state)
    chart    = generate_cost_flow_chart(state)
    briefing = generate_patient_briefing(state)
    audio    = generate_patient_audio_briefing(state)  # ADD THIS LINE

    state["agent_state"] = "DONE"
    state["outputs"] = {
        "aarav_preauth_letter": str(letter_a),
        "priya_preauth_letter": str(letter_p),
        "cost_flow_chart":      str(chart),
        "patient_briefing":     str(briefing),
        "patient_audio_briefing": str(audio),  # ADD THIS LINE
    }

    save_state(state, STATE_PATH)

    print(f"\n  [STATE] Agent state -> {state['agent_state']}")
    print("="*50)
    print("\n  ALL OUTPUTS GENERATED:")
    for k, v in state["outputs"].items():
        print(f"    {k:30s} -> {v}")
    print()



if __name__ == "__main__":
    run_output_generator()