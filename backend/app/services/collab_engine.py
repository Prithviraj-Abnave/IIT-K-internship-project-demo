"""Three-way merge engine for offline collaborative draft reconciliation."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def _clause_id(clause: dict[str, Any], fallback_idx: int) -> str:
    """Return the stable identifier for a clause dict."""
    raw_id = clause.get("id") or clause.get("clause_id")
    return str(raw_id) if raw_id else f"clause-{fallback_idx}"


def _index_clauses(clauses: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Index a list of clause dicts by their clause identifier."""
    indexed: dict[str, dict[str, Any]] = {}
    for idx, clause in enumerate(clauses, start=1):
        indexed[_clause_id(clause, idx)] = clause
    return indexed


def _ordered_clause_ids(
    base_map: dict[str, dict[str, Any]],
    server_map: dict[str, dict[str, Any]],
    local_map: dict[str, dict[str, Any]],
) -> list[str]:
    """Collect unique clause IDs in deterministic document order."""
    ordered: list[str] = []
    seen: set[str] = set()
    for mapping in (base_map, server_map, local_map):
        for cid in mapping:
            if cid not in seen:
                seen.add(cid)
                ordered.append(cid)
    return ordered


def merge_offline_draft(
    base_clauses: list[dict[str, Any]],
    local_clauses: list[dict[str, Any]],
    server_clauses: list[dict[str, Any]],
) -> dict[str, Any]:
    """Perform a clause-by-clause 3-way merge of an offline draft.

    Compares ``local_clauses`` (offline edits) and ``server_clauses``
    (current server head) against ``base_clauses`` (revision the user went
    offline from):

    - ``server == base``: keep ``local`` (no conflict).
    - ``local == base``: keep ``server`` (preserves concurrent server edits).
    - ``local == server``: converged, no conflict.
    - Otherwise: record a conflict preserving ``base_text``, ``local_text``,
      and ``server_text`` without silently discarding either change.
    """
    base_map = _index_clauses(base_clauses)
    local_map = _index_clauses(local_clauses)
    server_map = _index_clauses(server_clauses)

    merged_clauses: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []

    for cid in _ordered_clause_ids(base_map, server_map, local_map):
        base = base_map.get(cid)
        local = local_map.get(cid)
        server = server_map.get(cid)

        if server == base:
            if local is not None:
                merged_clauses.append(deepcopy(local))
        elif local == base:
            if server is not None:
                merged_clauses.append(deepcopy(server))
        elif local == server:
            if server is not None:
                merged_clauses.append(deepcopy(server))
        else:
            ref = server or local or base or {}
            conflicts.append(
                {
                    "clause_id": cid,
                    "heading": str(ref.get("heading") or cid),
                    "base_text": str((base or {}).get("text", "")),
                    "local_text": str((local or {}).get("text", "")),
                    "server_text": str((server or {}).get("text", "")),
                }
            )
            chosen = server if server is not None else local
            if chosen is not None:
                merged_clauses.append(deepcopy(chosen))

    return {
        "has_conflicts": len(conflicts) > 0,
        "merged_clauses": merged_clauses,
        "conflicts": conflicts,
    }
