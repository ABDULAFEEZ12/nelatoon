"""Make an AI-written plan safe to compile.

LLMs occasionally reference ids they never declared or produce odd numbers.
We repair what we can and return human-readable warnings instead of failing the job.
"""
from __future__ import annotations

from typing import Optional

from .plan_schema import ROOM_ANCHORS, ScenePlan


def sanitize_plan(plan: ScenePlan, target_duration_s: Optional[float] = None) -> tuple[ScenePlan, list[str]]:
    plan = plan.model_copy(deep=True)
    warnings: list[str] = []
    if not plan.shots:
        raise ValueError("Plan contains no shots")

    char_ids = {c.id for c in plan.characters}
    prop_ids = {p.id for p in plan.props}
    known = char_ids | prop_ids

    for shot in plan.shots:
        if not (0.5 <= shot.duration_s <= 30):
            warnings.append(f"shot {shot.id}: duration {shot.duration_s}s clamped")
            shot.duration_s = min(max(shot.duration_s, 0.5), 30)
        cam = shot.camera
        for attr in ("subject_id", "secondary_subject_id"):
            ref = getattr(cam, attr)
            if ref and ref not in known:
                warnings.append(f"shot {shot.id}: camera {attr} '{ref}' unknown, cleared")
                setattr(cam, attr, None)
        kept = []
        for a in shot.actions:
            if a.actor_id not in char_ids:
                warnings.append(f"shot {shot.id}: action actor '{a.actor_id}' unknown, dropped")
                continue
            a.start_s = min(max(a.start_s, 0.0), shot.duration_s)
            a.duration_s = min(max(a.duration_s, 0.1), shot.duration_s)
            if a.target_id and a.target_id not in known:
                a.target_id = None
            kept.append(a)
        shot.actions = kept

    ids = [c.id for c in plan.characters] + [p.id for p in plan.props]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        warnings.append(f"duplicate ids {sorted(dupes)}: later ones are ignored")
    kept_rel = []
    for r in plan.relations:
        if r.subject_id not in known:
            warnings.append(f"relation {r.subject_id} {r.relation} {r.target_id}: unknown subject, dropped")
            continue
        if r.target_id not in known and r.target_id not in ROOM_ANCHORS:
            warnings.append(f"relation {r.subject_id} {r.relation} {r.target_id}: unknown target, dropped")
            continue
        kept_rel.append(r)
    plan.relations = kept_rel

    if target_duration_s:
        total = plan.duration_s
        if abs(total - target_duration_s) > 1e-6:
            k = target_duration_s / total
            for shot in plan.shots:
                shot.duration_s *= k
                for a in shot.actions:
                    a.start_s *= k
                    a.duration_s *= k
                for d in shot.dialogue:
                    d.start_s *= k
            warnings.append(f"shot durations scaled x{k:.3f} so the plan is exactly {target_duration_s:g}s")

    total = plan.duration_s
    if total > 120:
        raise ValueError(f"Plan is {total:.0f}s long; MVP limit is 120s")
    return plan, warnings
