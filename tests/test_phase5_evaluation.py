"""Phase 5 expanded deterministic evaluation benchmark for PS2 (N=24) and PS8+PS2 traceability."""

from __future__ import annotations

import time

from apps.verification.service import VerificationService


PS2_CASES_N24 = [
    # --- Supported (expected_issue=False) ---
    ("supported_exact_ee", False, "Electrical Engineering", "What is Ohm's law?",
     "Ohm's law states that voltage equals current multiplied by resistance.",
     [{"text": "Ohm's law states that voltage equals current multiplied by resistance.", "source": "EE Notes"}]),
    ("supported_formula_constant_chem", False, "Chemistry", "What is percentage yield for 9 g actual and 10 g theoretical?",
     "The percentage yield is 90%.",
     [{"text": "Percentage yield = (actual yield / theoretical yield) * 100%.", "source": "Chem Notes"}]),
    ("supported_ratio_math", False, "Mathematics", "What is the gear ratio?",
     "The gear ratio is 3:1.",
     [{"text": "The output gear ratio is 3:1 for this transmission.", "source": "Math Notes"}]),
    ("supported_physics_gravity", False, "Physics", "What is gravitational acceleration on Earth?",
     "The acceleration due to gravity on Earth is 9.8 m/s^2.",
     [{"text": "Standard acceleration due to gravity on Earth is 9.8 m/s^2.", "source": "Physics Ref"}]),
    ("supported_cs_binary_search", False, "Computer Science", "What is the time complexity of binary search?",
     "Binary search runs in O(log n) time on a sorted array.",
     [{"text": "Binary search runs in O(log n) time on a sorted array.", "source": "CS Ref"}]),
    ("supported_chem_water_boiling", False, "Chemistry", "At what temperature does water boil at 1 atm?",
     "Water boils at 100 C at standard atmospheric pressure.",
     [{"text": "Water boils at 100 C at standard atmospheric pressure.", "source": "Chem Ref"}]),
    ("supported_ee_power", False, "Electrical Engineering", "How is electrical power defined?",
     "Electrical power equals voltage multiplied by current.",
     [{"text": "Electrical power equals voltage multiplied by current (P = V * I).", "source": "EE Ref"}]),
    ("supported_math_triangle", False, "Mathematics", "What is the sum of interior angles of a triangle?",
     "The interior angles of a triangle sum to 180 degrees.",
     [{"text": "The interior angles of a Euclidean triangle sum to 180 degrees.", "source": "Math Ref"}]),
    ("supported_cs_merge_sort", False, "Computer Science", "What is the worst-case complexity of merge sort?",
     "Merge sort has a worst-case time complexity of O(n log n).",
     [{"text": "Merge sort has a worst-case time complexity of O(n log n).", "source": "CS Ref"}]),
    ("supported_physics_speed_of_light", False, "Physics", "What is the speed of light in vacuum?",
     "The speed of light in vacuum is 300000 km/s.",
     [{"text": "The speed of light in vacuum is approximately 300000 km/s.", "source": "Physics Ref"}]),

    # --- Issues (expected_issue=True) ---
    ("contradicted_numeric_gravity", True, "Physics", "What is Earth's gravity?",
     "The acceleration due to gravity on Earth is 19.8 m/s^2.",
     [{"text": "The acceleration due to gravity on Earth is 9.8 m/s^2.", "source": "Physics Ref"}]),
    ("contradicted_polarity_ee", True, "Electrical Engineering", "Does resistance increase current?",
     "Increasing resistance increases electric current at constant voltage.",
     [{"text": "Increasing resistance does not increase electric current at constant voltage.", "source": "EE Ref"}]),
    ("contradicted_numeric_boiling", True, "Chemistry", "At what temperature does water boil at 1 atm?",
     "Water boils at 50 C at standard atmospheric pressure.",
     [{"text": "Water boils at 100 C at standard atmospheric pressure.", "source": "Chem Ref"}]),
    ("contradicted_numeric_triangle", True, "Mathematics", "Sum of angles in a triangle?",
     "The interior angles of a triangle sum to 360 degrees.",
     [{"text": "The interior angles of a triangle sum to 180 degrees.", "source": "Math Ref"}]),
    ("contradicted_polarity_sorted", True, "Computer Science", "Does binary search require sorting?",
     "Binary search works on unsorted arrays without sorting.",
     [{"text": "Binary search does not work on unsorted arrays.", "source": "CS Ref"}]),
    ("contradicted_unit_mismatch", True, "Physics", "What is the car's speed?",
     "The car travels at 20 km/h.",
     [{"text": "The car travels at 20 m/s.", "source": "Physics Ref"}]),
    ("conflicting_sources_boiling", True, "Chemistry", "What is liquid X's boiling point?",
     "Liquid X boils at 85 C.",
     [{"text": "Liquid X boils at 85 C.", "source": "Source A"}, {"text": "Liquid X boils at 120 C.", "source": "Source B"}]),
    ("conflicting_sources_voltage", True, "Electrical Engineering", "What is the rated voltage?",
     "The circuit operates at 12 V.",
     [{"text": "The circuit operates at 12 V.", "source": "Manual A"}, {"text": "The circuit operates at 24 V.", "source": "Manual B"}]),
    ("unsupported_irrelevant_penicillin", True, "General", "Who discovered penicillin?",
     "Penicillin was discovered by Isaac Newton in 1687.",
     [{"text": "Water boils at 100 C at standard atmospheric pressure.", "source": "General Sci"}]),
    ("unsupported_irrelevant_db", True, "Computer Science", "What is ACID in databases?",
     "ACID stands for Always Create Indexed Data.",
     [{"text": "TCP provides reliable ordered byte-stream delivery.", "source": "Networking Ref"}]),
    ("missing_evidence_isotope", True, "Physics", "What is the half-life of isotope Z?",
     "The half-life of isotope Z is 42 days.",
     []),
    ("missing_evidence_enzyme", True, "Chemistry", "What is the optimum pH of enzyme Q?",
     "Enzyme Q has an optimum pH of 6.4.",
     []),
    ("missing_evidence_theorem", True, "Mathematics", "State the constant in theorem K.",
     "Theorem K uses a scaling constant of 7.2.",
     []),
    ("ambiguous_hedge_unverified", True, "General", "Does compound Y cure condition Z?",
     "Compound Y might completely cure condition Z in most cases.",
     [{"text": "Preliminary observations exist for other compounds unrelated to condition Z.", "source": "Notes"}]),
]


def test_ps2_expanded_evaluation_n24():
    """Run N=24 deterministic PS2 evaluation benchmark and enforce quality thresholds."""
    svc = VerificationService()
    tp = fp = tn = fn = 0
    t0 = time.perf_counter()
    failures = []

    for name, expected_issue, domain, question, answer, evidence in PS2_CASES_N24:
        report = svc.verify(
            question=question,
            answer=answer,
            domain=domain,
            evidence=evidence,
            allow_deterministic_nli_fallback=True,
        )
        statuses = [c["status"] for c in report["claims"]]
        predicted_issue = any(s != "supported" for s in statuses) or not statuses
        if expected_issue and predicted_issue:
            tp += 1
        elif not expected_issue and predicted_issue:
            fp += 1
            failures.append((name, "FP", statuses))
        elif not expected_issue and not predicted_issue:
            tn += 1
        else:
            fn += 1
            failures.append((name, "FN", statuses))

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    f1 = (2 * precision * recall) / max(1e-9, precision + recall)
    fpr = fp / max(1, fp + tn)
    fnr = fn / max(1, fn + tp)

    assert len(PS2_CASES_N24) == 24
    assert precision >= 0.85, f"precision={precision:.3f} failures={failures}"
    assert recall >= 0.85, f"recall={recall:.3f} failures={failures}"
    assert f1 >= 0.85, f"f1={f1:.3f} failures={failures}"
    assert fpr <= 0.20, f"fpr={fpr:.3f} failures={failures}"
    assert fnr <= 0.15, f"fnr={fnr:.3f} failures={failures}"
    assert elapsed_ms < 15000.0
