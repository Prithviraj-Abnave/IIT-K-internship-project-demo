from __future__ import annotations

from collections import deque
import hashlib
import json
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.workspace import Revision


def _ancestor_distances(db: Session, start_rev_id: str) -> dict[str, int]:
    """Return shortest-path distances from start_rev_id to all reachable ancestors."""
    distances: dict[str, int] = {}
    queue: deque[tuple[str, int]] = deque([(start_rev_id, 0)])

    while queue:
        rev_id, dist = queue.popleft()
        if rev_id in distances:
            continue
        rev = db.get(Revision, rev_id)
        if rev is None:
            continue
        distances[rev_id] = dist
        for parent_id in (
            rev.parent_revision_id,
            rev.second_parent_revision_id,
            rev.base_revision_id,
        ):
            if parent_id and parent_id not in distances:
                queue.append((parent_id, dist + 1))

    return distances


def find_lca_revision(
    db: Session,
    src_rev_id: Optional[str],
    tgt_rev_id: Optional[str],
) -> Optional[str]:
    """Find the newest (closest) common ancestor revision ID in the revision DAG.

    Traverses parent_revision_id, second_parent_revision_id, and base_revision_id
    via BFS. Returns None if either revision ID is missing or no common ancestor exists.
    """
    if not src_rev_id or not tgt_rev_id:
        return None

    src_dists = _ancestor_distances(db, src_rev_id)
    tgt_dists = _ancestor_distances(db, tgt_rev_id)
    common_ids = set(src_dists.keys()) & set(tgt_dists.keys())
    if not common_ids:
        return None

    return min(
        common_ids,
        key=lambda cid: (
            src_dists[cid] + tgt_dists[cid],
            max(src_dists[cid], tgt_dists[cid]),
            src_dists[cid],
            cid,
        ),
    )


def compute_clauses_hash(clauses: list[dict[str, Any]]) -> str:
    """Compute deterministic SHA-256 hex digest of canonical clause JSON."""
    canonical = [
        {
            "id": str(c.get("id") or ""),
            "heading": str(c.get("heading") or ""),
            "text": str(c.get("text") or ""),
        }
        for c in clauses
    ]
    payload = json.dumps(canonical, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_merged_preview_hash(
    diffs: list[dict[str, Any]],
    resolutions: Optional[dict[str, str]] = None,
) -> str:
    """Compute deterministic SHA-256 hex digest of the exact combined preview text.

    Applies conflict resolutions (if provided) in clause order so partner approval
    is cryptographically bound to the exact combined text reviewed.
    """
    res_map = resolutions or {}
    preview_items: list[dict[str, Any]] = []

    for diff in diffs:
        cid = str(diff.get("clause_id") or "")
        heading = str(diff.get("heading") or cid)
        if cid in res_map:
            effective_text: Optional[str] = res_map[cid]
            is_unresolved = False
        else:
            effective_text = diff.get("merged_text")
            is_unresolved = bool(diff.get("has_conflict")) and effective_text is None

        if effective_text is None:
            if is_unresolved:
                preview_items.append(
                    {
                        "id": cid,
                        "heading": heading,
                        "text": None,
                        "conflict": True,
                    }
                )
            # Deleted clauses with no resolution override are omitted from combined preview.
            continue

        preview_items.append(
            {
                "id": cid,
                "heading": heading,
                "text": str(effective_text),
            }
        )

    payload = json.dumps(preview_items, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _relative_positions(
    clauses: list[dict[str, Any]],
    other_ids: set[str],
) -> dict[str, int]:
    """Return relative 0-based positions of clauses whose IDs also exist in other_ids."""
    pos: dict[str, int] = {}
    idx = 0
    for clause in clauses:
        cid = clause.get("id")
        if cid and cid in other_ids:
            pos[cid] = idx
            idx += 1
    return pos


def three_way_diff_clauses(
    base_clauses: list[dict[str, Any]],
    source_clauses: list[dict[str, Any]],
    target_clauses: list[dict[str, Any]],
    open_comments_by_clause: Optional[dict[str, list[dict[str, Any]]]] = None,
) -> tuple[list[dict[str, Any]], bool]:
    """Perform a 3-way clause-by-clause diff between base, source, and target.

    Detects unchanged, added, modified, deleted, moved, and conflict states,
    surfaces open comments anchored to each clause, and preserves source_ref.
    """
    base_map = {c["id"]: c for c in base_clauses if c.get("id")}
    source_map = {c["id"]: c for c in source_clauses if c.get("id")}
    target_map = {c["id"]: c for c in target_clauses if c.get("id")}

    base_ids = set(base_map.keys())
    source_ids = set(source_map.keys())
    target_ids = set(target_map.keys())

    base_rel_src = _relative_positions(base_clauses, source_ids)
    src_rel_base = _relative_positions(source_clauses, base_ids)
    base_rel_tgt = _relative_positions(base_clauses, target_ids)
    tgt_rel_base = _relative_positions(target_clauses, base_ids)

    ordered_ids: list[str] = []
    seen_ids: set[str] = set()
    for cl in list(base_clauses) + list(target_clauses) + list(source_clauses):
        cid = cl.get("id")
        if cid and cid not in seen_ids:
            seen_ids.add(cid)
            ordered_ids.append(cid)

    comments_map = open_comments_by_clause or {}
    diffs: list[dict[str, Any]] = []
    has_conflicts = False

    for cid in ordered_ids:
        b = base_map.get(cid)
        s = source_map.get(cid)
        t = target_map.get(cid)

        b_text = b.get("text") if b is not None else None
        s_text = s.get("text") if s is not None else None
        t_text = t.get("text") if t is not None else None

        b_heading = b.get("heading") if b is not None else None
        s_heading = s.get("heading") if s is not None else None
        t_heading = t.get("heading") if t is not None else None

        b_ref = b.get("source_ref") if b is not None else None
        s_ref = s.get("source_ref") if s is not None else None
        t_ref = t.get("source_ref") if t is not None else None

        open_comments = list(comments_map.get(cid, []))

        heading = s_heading or t_heading or b_heading or cid
        source_ref = b_ref or s_ref or t_ref
        conflict = False
        merged_text: Optional[str] = None

        if b is None:
            # Clause did not exist in base: added on one or both sides.
            if s is not None and t is None:
                change_type = "added"
                merged_text = s_text
                heading = s_heading or cid
                source_ref = s_ref
            elif s is None and t is not None:
                change_type = "added"
                merged_text = t_text
                heading = t_heading or cid
                source_ref = t_ref
            elif s_text == t_text:
                change_type = "added"
                merged_text = s_text
                heading = s_heading or t_heading or cid
                source_ref = s_ref or t_ref
            else:
                change_type = "conflict"
                merged_text = None
                conflict = True
                heading = s_heading or t_heading or cid
                source_ref = s_ref or t_ref
        elif s is None and t is None:
            # Deleted on both sides.
            change_type = "deleted"
            merged_text = None
            heading = b_heading or cid
            source_ref = b_ref
        elif s is None and t is not None:
            # Deleted in source; kept or modified in target.
            if t_text != b_text or open_comments:
                change_type = "conflict"
                merged_text = None
                conflict = True
                heading = t_heading or b_heading or cid
                source_ref = t_ref or b_ref
            else:
                change_type = "deleted"
                merged_text = None
                heading = b_heading or cid
                source_ref = b_ref
        elif s is not None and t is None:
            # Deleted in target; kept or modified in source.
            if s_text != b_text or open_comments:
                change_type = "conflict"
                merged_text = None
                conflict = True
                heading = s_heading or b_heading or cid
                source_ref = s_ref or b_ref
            else:
                change_type = "deleted"
                merged_text = None
                heading = b_heading or cid
                source_ref = b_ref
        else:
            # Present in base, source, and target.
            if s_text == b_text and t_text == b_text:
                moved_in_src = base_rel_src.get(cid) != src_rel_base.get(cid)
                moved_in_tgt = base_rel_tgt.get(cid) != tgt_rel_base.get(cid)
                change_type = "moved" if (moved_in_src or moved_in_tgt) else "unchanged"
                merged_text = s_text
                source_ref = s_ref or t_ref or b_ref
            elif s_text == t_text:
                change_type = "modified"
                merged_text = s_text
                source_ref = s_ref or t_ref or b_ref
            elif t_text == b_text:
                change_type = "modified"
                merged_text = s_text
                heading = s_heading or t_heading or b_heading or cid
                source_ref = s_ref or b_ref
            elif s_text == b_text:
                change_type = "modified"
                merged_text = t_text
                heading = t_heading or s_heading or b_heading or cid
                source_ref = t_ref or b_ref
            else:
                change_type = "conflict"
                merged_text = None
                conflict = True
                source_ref = s_ref or t_ref or b_ref

        if conflict:
            has_conflicts = True

        diffs.append(
            {
                "clause_id": cid,
                "heading": heading,
                "change_type": change_type,
                "base_text": b_text,
                "source_text": s_text,
                "target_text": t_text,
                "has_conflict": conflict,
                "merged_text": merged_text,
                "source_ref": source_ref,
                "open_comments": open_comments,
            }
        )

    return diffs, has_conflicts


def _get_field(obj: Any, name: str) -> Any:
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)


def is_approval_valid_for_snapshot(
    approvals: list[Any],
    src_head_id: Optional[str],
    tgt_head_id: Optional[str],
    preview_hash: str,
) -> bool:
    """Return True if the latest approval matches the exact snapshot and preview hash."""
    if not approvals or not src_head_id or not preview_hash:
        return False

    ordered = sorted(
        approvals,
        key=lambda a: (
            _get_field(a, "created_at") or "",
            _get_field(a, "id") or 0,
        ),
        reverse=True,
    )
    latest = ordered[0]
    return (
        _get_field(latest, "decision") == "Approved"
        and _get_field(latest, "approved_revision_id") == src_head_id
        and _get_field(latest, "target_revision_id") == tgt_head_id
        and _get_field(latest, "merged_content_hash") == preview_hash
    )
