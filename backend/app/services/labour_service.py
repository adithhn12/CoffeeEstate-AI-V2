from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from app.models.estate import Estate, Section
from app.services.estate_service import (
    get_or_create_settings,
    enrich_section,
    get_available_worker_count,
)


def _largest_remainder_allocate(scores: List[float], total_workers: int) -> List[int]:
    if total_workers <= 0 or not scores:
        return [0] * len(scores)
    total_score = sum(scores)
    if total_score <= 0:
        return [0] * len(scores)

    exact = [(s / total_score) * total_workers for s in scores]
    floors = [int(x) for x in exact]
    remainders = [(exact[i] - floors[i], i) for i in range(len(scores))]
    remaining = total_workers - sum(floors)

    remainders.sort(key=lambda pair: (-pair[0], pair[1]))
    for k in range(remaining):
        _, idx = remainders[k]
        floors[idx] += 1

    return floors


def generate_labour_recommendation(
    db: Session,
    estate: Estate,
    user_id: int,
    allow_outdated_override: bool = False,
    override_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Continuous, deterministic workforce allocation & reallocation algorithm.

    Considers:
    1. Available workforce (present active workers or capacity).
    2. Section analysis freshness (Outdated & Not Analysed excluded unless overridden).
    3. Harvest operation status & post-harvest re-analysis requirement:
       - Sections whose latest operation is 'completed' with needs_reanalysis=True are excluded
         until fresh images are uploaded so workers are reallocated to active/ready sections.
       - Active 'in_progress' operations with remaining_kg / expected_target_kg scale urgency
         proportionally to remaining workload.
    4. Section acreage & ripeness urgency (1.00*Ripe + 1.15*Overripe + 0.25*SemiRipe).
    """
    cfg = get_or_create_settings(db, user_id)
    ready_thresh = getattr(cfg, "harvest_ready_threshold_pct", 65.0) or 65.0
    sections = db.query(Section).filter(Section.estate_id == estate.id).order_by(Section.id).all()
    worker_stats = get_available_worker_count(db, estate)
    available_workers = worker_stats["available_workers"]

    enriched = [
        enrich_section(db, s, user_id, cfg.freshness_days_limit, cfg.due_soon_days, ready_thresh)
        for s in sections
    ]

    known_acres = [s["area_acres"] for s in enriched if s["area_acres"] is not None and s["area_acres"] > 0]
    fallback_acres = (sum(known_acres) / len(known_acres)) if known_acres else (
        (estate.total_acres / len(enriched)) if enriched and estate.total_acres else 1.0
    )

    warnings: List[str] = []
    outdated_names = [s["name"] for s in enriched if s["freshness_status"] == "Outdated"]
    unanalyzed_names = [s["name"] for s in enriched if s["freshness_status"] == "Not Analysed"]
    reanalysis_names = [
        s["name"] for s in enriched
        if s.get("active_operation") and s["active_operation"]["status"] == "completed" and s["active_operation"]["needs_reanalysis"]
    ]

    if unanalyzed_names:
        warnings.append(
            f"Unanalyzed sections excluded ({len(unanalyzed_names)}): {', '.join(unanalyzed_names)}."
        )
    if reanalysis_names:
        warnings.append(
            f"Completed harvest sections awaiting re-analysis ({len(reanalysis_names)}): {', '.join(reanalysis_names)}. "
            "Upload fresh post-harvest photos to assess remaining cherries before reallocating workers there."
        )
    if outdated_names and not allow_outdated_override:
        warnings.append(
            f"Outdated sections excluded ({len(outdated_names)}): {', '.join(outdated_names)} "
            f"(older than {cfg.freshness_days_limit} days). Re-analyze or enable explicit admin override."
        )
    elif outdated_names and allow_outdated_override:
        warnings.append(
            f"Admin override active: Outdated sections ({', '.join(outdated_names)}) included using historical data."
        )

    eligible_indices: List[int] = []
    scores: List[float] = []
    rows: List[Dict[str, Any]] = []

    for idx, s in enumerate(enriched):
        la = s["latest_analysis"]
        op = s.get("active_operation")
        op_status = op["status"] if op else "none"
        freshness = s["freshness_status"]
        eff_acres = s["area_acres"] if (s["area_acres"] is not None and s["area_acres"] > 0) else fallback_acres
        acreage_note = f"{eff_acres:.1f} ac" if s["area_acres"] else f"~{eff_acres:.1f} ac (est.)"

        base_row = {
            "section_id": s["id"],
            "section_name": s["name"],
            "section_code": s["section_code"],
            "area_acres": s["area_acres"],
            "effective_acres": round(eff_acres, 2),
            "ripe_pct": la["red_pct"] if la else 0.0,
            "semi_ripe_pct": la["yellow_pct"] if la else 0.0,
            "unripe_pct": la["green_pct"] if la else 0.0,
            "overripe_pct": la["dark_brown_pct"] if la else 0.0,
            "freshness_status": freshness,
            "harvest_priority": s["harvest_priority"],
            "harvest_status": op_status,
            "workflow_stage": s["workflow_stage"],
            "actual_harvested_kg": op["actual_harvested_kg"] if op else 0.0,
            "remaining_kg": op["remaining_kg"] if op else None,
            "eligible": False,
            "workload_score": 0.0,
            "recommended_workers": 0,
            "current_assigned_workers": s["assigned_workers"],
            "move_delta": -s["assigned_workers"],
            "explanation": "",
        }

        if la is None:
            base_row["explanation"] = "Excluded: No ripeness analysis available yet. Upload images first."
            rows.append(base_row)
            continue

        if op and op["status"] == "completed" and op["needs_reanalysis"]:
            base_row["explanation"] = (
                f"Harvesting completed ({op['actual_harvested_kg']} kg). "
                "Re-analyze section with fresh photos before allocating more workers."
            )
            rows.append(base_row)
            continue

        if freshness == "Outdated" and not allow_outdated_override:
            base_row["explanation"] = (
                f"Excluded: Latest analysis is {s['days_since_analysis']} days old "
                f"(limit {cfg.freshness_days_limit}d). Fresh analysis required."
            )
            rows.append(base_row)
            continue

        ripe_p = la["red_pct"]
        overripe_p = la["dark_brown_pct"]
        semi_p = la["yellow_pct"]

        urgency = (ripe_p * 1.0 + overripe_p * 1.15 + semi_p * 0.25) / 100.0
        if (ripe_p + overripe_p) < 10.0 and semi_p < 20.0:
            urgency = max(0.05, urgency)
        else:
            urgency = max(0.15, urgency)

        # Scale by remaining target fraction if an active operation has a target
        remaining_factor = 1.0
        remaining_note = ""
        if op and op["status"] in ("in_progress", "paused") and op["expected_target_kg"]:
            rem_ratio = (op["remaining_kg"] or 0.0) / op["expected_target_kg"]
            remaining_factor = max(0.20, min(1.0, rem_ratio))
            remaining_note = f", {op['remaining_kg']}kg/{op['expected_target_kg']}kg remaining"

        workload_score = round(eff_acres * urgency * remaining_factor, 3)
        eligible_indices.append(idx)
        scores.append(workload_score)

        override_tag = " [Outdated Override]" if freshness == "Outdated" else ""
        base_row["eligible"] = True
        base_row["workload_score"] = workload_score
        base_row["explanation"] = (
            f"Included{override_tag}: {acreage_note}, {ripe_p:.1f}% ripe"
            f"{f', {overripe_p:.1f}% overripe' if overripe_p >= 10 else ''}"
            f"{remaining_note} → workload {workload_score:.2f}."
        )
        rows.append(base_row)

    insufficient_data = len(eligible_indices) == 0
    if insufficient_data:
        warnings.append(
            "Insufficient eligible sections for labour allocation. Analyze sections or clear re-analysis requirements."
        )
    elif available_workers == 0:
        warnings.append("No available/present workers found.")
    else:
        allocs = _largest_remainder_allocate(scores, available_workers)
        for pos, row_idx in enumerate(eligible_indices):
            rows[row_idx]["recommended_workers"] = allocs[pos]

    # Compute movement delta & reallocation guidance
    for r in rows:
        delta = r["recommended_workers"] - r["current_assigned_workers"]
        r["move_delta"] = delta
        if delta > 0:
            r["explanation"] += f" Reallocate +{delta} worker(s) here."
        elif delta < 0:
            r["explanation"] += f" Release {abs(delta)} worker(s) for higher-priority sections."

    total_recommended = sum(r["recommended_workers"] for r in rows)

    return {
        "estate_id": estate.id,
        "estate_name": estate.name,
        "available_workers": available_workers,
        "total_recommended_workers": total_recommended,
        "unallocated_workers": max(0, available_workers - total_recommended),
        "eligible_sections_count": len(eligible_indices),
        "total_sections_count": len(enriched),
        "insufficient_data": insufficient_data,
        "allow_outdated_override": allow_outdated_override,
        "override_reason": override_reason,
        "freshness_days_limit": cfg.freshness_days_limit,
        "algorithm_note": (
            "Continuous Workload Reallocation (Largest Remainder Method): "
            "Workload = Effective Acreage × (1.00×Ripe% + 1.15×Overripe% + 0.25×SemiRipe%) × Remaining Target Ratio. "
            "Completed operations awaiting re-analysis and outdated sections are excluded until updated."
        ),
        "warnings": warnings,
        "sections": rows,
    }
