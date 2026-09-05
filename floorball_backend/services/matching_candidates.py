"""Build the deliberately small candidate list used by manual player matching."""

from collections.abc import Iterable, Mapping
from typing import Any


def select_matching_candidates(
    annotation_rows: Iterable[Any],
    track_frame_counts: Mapping[int, int],
    max_candidates: int,
) -> list[dict[str, Any]]:
    """Return one representative crop per longest-lived track.

    A tracker can create hundreds of short-lived IDs from spectators or
    occlusions.  The roster size is a practical upper bound for the simple
    two-column matching view, so only that many longest tracks are shown.
    """
    representatives: dict[int, dict[str, Any]] = {}
    for row in annotation_rows:
        track_id = int(row.trackId if hasattr(row, "trackId") else row["trackId"])
        if track_id in representatives:
            continue
        def value(name: str):
            return getattr(row, name) if hasattr(row, name) else row.get(name)
        representatives[track_id] = {
            "trackId": track_id,
            "trackImage": value("targetImagePath"),
            "role": value("predict_role") or "Player",
        }

    ordered_ids = sorted(
        representatives,
        key=lambda track_id: (-int(track_frame_counts.get(track_id, 0)), track_id),
    )
    return [representatives[track_id] for track_id in ordered_ids[:max(0, max_candidates)]]
