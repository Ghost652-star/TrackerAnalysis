"""比赛技术统计的标准化、校验和文件解析。

导入文件永远先转换为可编辑草稿；只有通过 ``validate_match_draft``
的草稿才允许由 API 写入数据库。
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from typing import Any


PLAYER_NUMERIC_FIELDS = (
    "minutes", "points", "rebounds", "assists", "steals", "blocks",
    "twoPtMade", "twoPtAttempted", "threePtMade", "threePtAttempted",
    "freeThrowMade", "freeThrowAttempted", "defensiveRebounds",
    "offensiveRebounds", "potentialAssists", "turnovers", "plusMinus",
    "efficiency",
)
PERCENT_FIELDS = ("usageRatePct", "trueShootingPct")

_COLUMN_ALIASES = {
    "球队": "teamName", "队伍": "teamName", "team": "teamName", "team_name": "teamName",
    "号码": "jerseyNumber", "球衣号": "jerseyNumber", "jersey_number": "jerseyNumber",
    "姓名": "playerName", "球员": "playerName", "player_name": "playerName",
    "上场时间": "minutes", "minutes": "minutes", "得分": "points", "points": "points",
    "篮板": "rebounds", "rebounds": "rebounds", "助攻": "assists", "assists": "assists",
    "抢断": "steals", "steals": "steals", "盖帽": "blocks", "blocks": "blocks",
    "2分": "twoPt", "两分": "twoPt", "two_pt": "twoPt",
    "3分": "threePt", "三分": "threePt", "three_pt": "threePt",
    "罚球": "freeThrow", "free_throw": "freeThrow",
    "后板": "defensiveRebounds", "后场篮板": "defensiveRebounds",
    "前板": "offensiveRebounds", "前场篮板": "offensiveRebounds",
    "潜在助攻": "potentialAssists", "失误": "turnovers", "turnovers": "turnovers",
    "球权使用率": "usageRatePct", "usage_rate_pct": "usageRatePct",
    "真实命中率": "trueShootingPct", "true_shooting_pct": "trueShootingPct",
    "正负值": "plusMinus", "plus_minus": "plusMinus", "效率值": "efficiency", "efficiency": "efficiency",
    "match_date": "matchDate", "比赛日期": "matchDate", "venue": "venue", "场地": "venue",
    "team_score": "teamScore", "球队得分": "teamScore",
    "name_needs_review": "nameNeedsReview",
    "two_pt_made": "twoPtMade", "two_pt_attempted": "twoPtAttempted",
    "three_pt_made": "threePtMade", "three_pt_attempted": "threePtAttempted",
    "free_throw_made": "freeThrowMade", "free_throw_attempted": "freeThrowAttempted",
    "defensive_rebounds": "defensiveRebounds", "offensive_rebounds": "offensiveRebounds",
    "potential_assists": "potentialAssists",
}


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _number(value: Any, default: int | float = 0) -> int | float:
    text = _text(value).replace("%", "")
    if not text or text in {"-", "--", "N/A"}:
        return default
    try:
        number = float(text)
    except ValueError:
        return default
    return int(number) if number.is_integer() else number


def _shooting_pair(value: Any, made: Any, attempted: Any) -> tuple[int, int]:
    if _text(value) and "/" in _text(value):
        left, right = _text(value).split("/", 1)
        return int(_number(left)), int(_number(right))
    return int(_number(made)), int(_number(attempted))


def _boolean(value: Any) -> bool:
    return _text(value).lower() in {"1", "true", "yes", "是"} if not isinstance(value, bool) else value


def _normalized_player(raw: dict[str, Any]) -> dict[str, Any]:
    player = {
        "teamName": _text(raw.get("teamName")),
        "jerseyNumber": _text(raw.get("jerseyNumber")),
        "playerName": _text(raw.get("playerName")),
        "nameNeedsReview": _boolean(raw.get("nameNeedsReview", False)),
    }
    for field in PLAYER_NUMERIC_FIELDS:
        player[field] = _number(raw.get(field))
    for field in PERCENT_FIELDS:
        player[field] = _number(raw.get(field), default=0)
    player["twoPtMade"], player["twoPtAttempted"] = _shooting_pair(
        raw.get("twoPt"), raw.get("twoPtMade"), raw.get("twoPtAttempted")
    )
    player["threePtMade"], player["threePtAttempted"] = _shooting_pair(
        raw.get("threePt"), raw.get("threePtMade"), raw.get("threePtAttempted")
    )
    player["freeThrowMade"], player["freeThrowAttempted"] = _shooting_pair(
        raw.get("freeThrow"), raw.get("freeThrowMade"), raw.get("freeThrowAttempted")
    )
    return player


def normalize_match_draft(payload: dict[str, Any]) -> dict[str, Any]:
    """返回前后端共用的标准化草稿，不会访问数据库。"""
    raw_match = payload.get("match") or {}
    match = {
        "matchDate": _text(raw_match.get("matchDate")),
        "venue": _text(raw_match.get("venue")),
        "teamAName": _text(raw_match.get("teamAName")),
        "teamBName": _text(raw_match.get("teamBName")),
        "teamAScore": int(_number(raw_match.get("teamAScore"))),
        "teamBScore": int(_number(raw_match.get("teamBScore"))),
    }
    return {
        "match": match,
        "teamStats": list(payload.get("teamStats") or []),
        "playerStats": [_normalized_player(row) for row in payload.get("playerStats") or []],
        "warnings": list(payload.get("warnings") or []),
    }


def validate_match_draft(draft: dict[str, Any]) -> dict[str, list[str]]:
    """校验草稿。errors 非空时，调用方不得将草稿写入数据库。"""
    errors: list[str] = []
    warnings: list[str] = list(draft.get("warnings") or [])
    match = draft.get("match") or {}
    team_names = [match.get("teamAName", "").strip(), match.get("teamBName", "").strip()]
    if not all(team_names) or team_names[0] == team_names[1]:
        errors.append("必须填写两支不同的球队名称")
    scores = {team_names[0]: match.get("teamAScore", 0), team_names[1]: match.get("teamBScore", 0)}
    totals: dict[str, int] = defaultdict(int)
    players = draft.get("playerStats") or []
    if not players:
        errors.append("至少需要一名球员统计")

    for index, player in enumerate(players, start=1):
        label = f"第{index}名球员"
        if not player.get("teamName") or player.get("teamName") not in scores:
            errors.append(f"{label}未归属到本场两队之一")
        if not (player.get("playerName") or player.get("jerseyNumber")):
            errors.append(f"{label}必须填写姓名或球衣号")
        for made_field, attempted_field, name in (
            ("twoPtMade", "twoPtAttempted", "两分"),
            ("threePtMade", "threePtAttempted", "三分"),
            ("freeThrowMade", "freeThrowAttempted", "罚球"),
        ):
            if player.get(made_field, 0) > player.get(attempted_field, 0):
                errors.append(f"{label}{name}命中数不能大于出手数")
        shot_points = (
            2 * player.get("twoPtMade", 0)
            + 3 * player.get("threePtMade", 0)
            + player.get("freeThrowMade", 0)
        )
        if player.get("points", 0) != shot_points:
            errors.append(f"{label}得分与投篮/罚球计算结果不一致")
        offensive = player.get("offensiveRebounds", 0)
        defensive = player.get("defensiveRebounds", 0)
        rebounds = player.get("rebounds", 0)
        if (offensive or defensive) and rebounds != offensive + defensive:
            warnings.append(f"{label}篮板与前场/后场篮板之和不一致")
        if player.get("nameNeedsReview"):
            warnings.append(f"{label}姓名需要人工确认")
        totals[player.get("teamName", "")] += int(player.get("points", 0))

    for team_name, score in scores.items():
        if team_name and totals[team_name] != score:
            errors.append(f"{team_name}球员得分合计({totals[team_name]})与球队得分({score})不一致")
    return {"errors": errors, "warnings": warnings}


def parse_csv_bytes(content: bytes) -> dict[str, Any]:
    """解析 UTF-8/BOM CSV，输出只包含球员行的原始草稿。"""
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows: list[dict[str, Any]] = []
    for row in reader:
        normalized = {}
        for key, value in row.items():
            canonical = _COLUMN_ALIASES.get(_text(key).lower(), _text(key))
            normalized[canonical] = value
        if _text(normalized.get("teamName")) and (
            _text(normalized.get("playerName")) or _text(normalized.get("jerseyNumber"))
        ):
            rows.append(normalized)
    teams: list[tuple[str, int]] = []
    for row in rows:
        name = _text(row.get("teamName"))
        score = int(_number(row.get("teamScore")))
        if name and name not in [existing[0] for existing in teams]:
            teams.append((name, score))
    first = rows[0] if rows else {}
    match = {
        "matchDate": _text(first.get("matchDate")),
        "venue": _text(first.get("venue")),
        "teamAName": teams[0][0] if len(teams) > 0 else "",
        "teamBName": teams[1][0] if len(teams) > 1 else "",
        "teamAScore": teams[0][1] if len(teams) > 0 else 0,
        "teamBScore": teams[1][1] if len(teams) > 1 else 0,
    }
    return {"match": match, "playerStats": rows}
