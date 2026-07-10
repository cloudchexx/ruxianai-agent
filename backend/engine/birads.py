from __future__ import annotations

from typing import Any, Dict, List, Tuple


def birads_classify(malignancy_score: float) -> Tuple[str, str]:
    """Map a malignancy probability to a BI-RADS category and description.

    BI-RADS mapping for mammography AI — adapted from ACR BI-RADS Atlas 5th ed.:

        Category | Score range    | Description
        ---------|----------------|------------------------------------------
        1        | < 0.02         | Negative
        2        | 0.02 – < 0.05  | Benign finding
        3        | 0.05 – < 0.20  | Probably benign (short-interval follow-up)
        4A       | 0.20 – < 0.40  | Low suspicion for malignancy
        4B       | 0.40 – < 0.70  | Moderate suspicion for malignancy
        4C       | 0.70 – < 0.95  | High suspicion for malignancy
        5        | >= 0.95        | Highly suggestive of malignancy
        0        | (N/A)          | Incomplete — additional imaging needed

    Args:
        malignancy_score: Malignant probability in [0.0, 1.0].

    Returns:
        (birads_code, description) — e.g. ("4B", "Moderate suspicion for malignancy").
    """
    if malignancy_score < 0.02:
        return "1", "Negative"
    elif malignancy_score < 0.05:
        return "2", "Benign finding"
    elif malignancy_score < 0.20:
        return "3", "Probably benign"
    elif malignancy_score < 0.40:
        return "4A", "Low suspicion for malignancy"
    elif malignancy_score < 0.70:
        return "4B", "Moderate suspicion for malignancy"
    elif malignancy_score < 0.95:
        return "4C", "High suspicion for malignancy"
    else:
        return "5", "Highly suggestive of malignancy"


def birads_from_lesions(lesions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Assign BI-RADS categories to each lesion based on confidence score.

    Each lesion dict is mutated in-place with these additional keys:
        birads:             str — BI-RADS code (e.g. "4B")
        birads_description: str — human-readable description
        suspicion:          str — "high" | "moderate" | "low"

    Args:
        lesions: List of lesion dicts. Each must have a "confidence" key (float).

    Returns:
        The same list (mutated in-place).
    """
    for lesion in lesions:
        score = lesion.get("confidence", 0.5)
        birads, desc = birads_classify(score)
        lesion["birads"] = birads
        lesion["birads_description"] = desc

        if score > 0.5:
            lesion["suspicion"] = "high"
        elif score > 0.2:
            lesion["suspicion"] = "moderate"
        else:
            lesion["suspicion"] = "low"

    return lesions
