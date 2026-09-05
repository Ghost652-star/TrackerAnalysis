"""Persist video-analysis images outside the database.

Track IDs belong only to one task.  Once a track is manually linked to a
real player, its generated images are copied into that player's match/period
directory and a small JSON manifest records the relative filenames.
"""

import json
import os
import shutil
from pathlib import Path
from typing import Mapping


def player_artifact_directory(
    results_root: str,
    match_id: int,
    period: int,
    task_id: str,
    player_id: int,
) -> str:
    """Return the stable on-disk directory for one player's one-period result."""
    return os.path.join(
        results_root,
        "player_artifacts",
        f"match_{match_id}",
        f"period_{period}",
        f"task_{task_id}",
        f"player_{player_id}",
    )


def write_player_artifact_manifest(
    results_root: str,
    match_id: int,
    period: int,
    task_id: str,
    player_id: int,
    artifacts: Mapping[str, str | None],
) -> str:
    """Copy existing images and write their filenames to ``manifest.json``.

    The manifest intentionally contains only relative filenames.  The caller
    can serve this directory through the existing ``/results`` static mount,
    while MySQL continues to store only structured official statistics and
    numeric video measurements.
    """
    target_dir = player_artifact_directory(results_root, match_id, period, task_id, player_id)
    Path(target_dir).mkdir(parents=True, exist_ok=True)
    saved: dict[str, str] = {}

    for artifact_name, source_path in artifacts.items():
        if not source_path or not os.path.isfile(source_path):
            continue
        extension = Path(source_path).suffix or ".png"
        filename = f"{artifact_name}{extension}"
        shutil.copy2(source_path, os.path.join(target_dir, filename))
        saved[artifact_name] = filename

    manifest_path = os.path.join(target_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as file:
        json.dump(
            {
                "matchId": match_id,
                "period": period,
                "taskId": task_id,
                "playerId": player_id,
                "artifacts": saved,
            },
            file,
            ensure_ascii=False,
            indent=2,
        )
    return manifest_path
