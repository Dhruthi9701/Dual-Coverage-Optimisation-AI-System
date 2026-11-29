"""
DuCO-Agent | Main Entry Point
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Usage:
    python main.py                  # run full pipeline
    python main.py --step intake    # run only intake agent
    python main.py --step cob       # run only COB engine
    python main.py --step output    # run only output generator

Agent State Machine:
    INTAKE -> REFLECTING -> COB_READY
           -> COB_REASONING -> OUTPUT_READY
           -> GENERATING_OUTPUTS -> DONE
"""

import os
import sys
import time
import argparse
from pathlib import Path
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent))
load_dotenv()


def print_banner() -> None:
    """Print the DuCO-Agent ASCII startup banner."""
    print("""
+======================================================+
|                                                      |
|           DuCO-Agent  v1.0                           |
|   Dual Coverage Optimisation Agentic AI System       |
|                                                      |
|   Patients : Aarav Sen & Priya Sen, Mumbai           |
|   Plans    : Insurer1 Plan A  +  Insurer2 Plan B     |
|                                                      |
+======================================================+
""")


def check_env() -> None:
    """Verify GEMINI_API_KEY is configured before running intake."""
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        print("  [ERROR] GEMINI_API_KEY environment variable is not set.")
        print("  Set it with:  set GEMINI_API_KEY=your-key-here")
        sys.exit(1)
    print(f"  [ENV] GEMINI_API_KEY detected ({key[:8]}...)")


def check_inputs() -> None:
    """Ensure all required mock input files exist on disk."""
    required = [
        Path("data/mock_inputs/user_query.txt"),
        Path("data/mock_inputs/aarav_mri_report.pdf"),
        Path("data/mock_inputs/priya_pt_invoice.png"),
        Path("data/mock_inputs/surgeon_estimate.jpg"),
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        print("  [ERROR] Missing input files:")
        for m in missing:
            print(f"    - {m}")
        print("\n  Run:  python scripts/generate_mock_inputs.py")
        sys.exit(1)
    print(f"  [ENV] All {len(required)} mock input files found.")


def run_step_intake() -> dict:
    """Execute Step 1: Intake and self-reflection agent."""
    print("\n" + "-"*54)
    print("  STEP 1 of 3 -- INTAKE AGENT")
    print("-"*54)
    from src.agents.intake_agent import run_intake_agent
    return run_intake_agent()


def run_step_cob(force: bool = False) -> dict:
    """Execute Step 2: Coordination of Benefits reasoning engine."""
    print("\n" + "-"*54)
    print("  STEP 2 of 3 -- COB ENGINE")
    print("-"*54)
    from src.engine.cob_engine import run_cob_engine
    return run_cob_engine(force=force)


def run_step_output() -> None:
    """Execute Step 3: PDF, chart, and briefing output generator."""
    print("\n" + "-"*54)
    print("  STEP 3 of 3 -- OUTPUT GENERATOR")
    print("-"*54)
    from src.agents.output_generator import run_output_generator
    run_output_generator()


def print_final_summary() -> None:
    """Display a summary table of COB payouts and generated outputs."""
    from src.utils.helpers import load_state
    state_path = Path("data/state.json")
    if not state_path.exists():
        return
    state = load_state(state_path)

    cob  = state.get("cob_results", {})
    a    = cob.get("aarav_surgery", {}).get("payment_breakdown", {})
    p    = cob.get("priya_pt",      {}).get("payment_breakdown", {})
    fam  = cob.get("family_summary", {})
    outs = state.get("outputs", {})

    print("""
+======================================================+
|              DUCO-AGENT PIPELINE COMPLETE            |
+======================================================+""")
    print(f"|  Aarav Surgery  -> Insurer2 pays: Rs.{a.get('primary_pays_inr', 0):>10,.0f}       |")
    print(f"|                    Insurer1 pays: Rs.{a.get('secondary_pays_inr', 0):>10,.0f}       |")
    print(f"|                    Aarav pays  : Rs.{a.get('patient_pays_inr', 0):>10,.0f}       |")
    print(f"|------------------------------------------------------|")
    print(f"|  Priya PT Bills -> Insurer1 pays: Rs.{p.get('primary_pays_inr', 0):>10,.0f}       |")
    print(f"|                    Insurer2 pays: Rs.{p.get('secondary_pays_inr', 0):>10,.0f}       |")
    print(f"|                    Priya pays  : Rs.{p.get('patient_pays_inr', 0):>10,.0f}       |")
    print(f"|------------------------------------------------------|")
    print(f"|  Family SAVES   : Rs.{fam.get('total_savings_inr', 0):>10,.0f} ({fam.get('savings_percent', 0.0):.1f}%)       |")
    print(f"|------------------------------------------------------|")
    print(f"|  Outputs in outputs/ folder:                         |")
    for key in ["aarav_preauth_letter", "priya_preauth_letter", "cost_flow_chart", "patient_briefing", "patient_audio_briefing"]:
        val = outs.get(key, "")
        short = Path(val).name if val else "N/A"
        print(f"|    {short:<50}|")
    print("+======================================================+")


def main() -> None:
    """Parse CLI arguments and run the requested DuCO-Agent pipeline step(s)."""
    print_banner()
    parser = argparse.ArgumentParser(description="DuCO-Agent pipeline runner")
    parser.add_argument("--step", choices=["intake","cob","output"], default=None,
                        help="Run one step only (default: full pipeline)")
    parser.add_argument("--force", action="store_true",
                        help="Proceed with COB step even if intake validation failed")
    args = parser.parse_args()

    t0 = time.time()
    print("\n  [PRE-FLIGHT CHECKS]")
    if args.step in (None, "intake"):
        check_env()
        check_inputs()

    if args.step == "intake":
        run_step_intake()
    elif args.step == "cob":
        run_step_cob(force=args.force)
    elif args.step == "output":
        run_step_output()
    else:
        run_step_intake()
        run_step_cob(force=args.force)
        run_step_output()
        print_final_summary()

    print(f"\n  Total runtime: {round(time.time()-t0,1)}s\n")


if __name__ == "__main__":
    main()