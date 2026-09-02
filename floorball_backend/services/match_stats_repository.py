"""比赛技术统计的数据库读写与报告上下文构建。"""

from __future__ import annotations

from datetime import date, datetime
import os
from typing import Any

from sqlalchemy.orm import Session

from models.match_stats import Match, MatchPlayerStat, MatchTeamStat
from models.association import Association
from models.task import Task
from services.match_stats import PLAYER_NUMERIC_FIELDS, validate_match_draft


_TEAM_TOTAL_FIELDS = (
    "points", "rebounds", "assists", "steals", "blocks", "turnovers",
    "twoPtMade", "twoPtAttempted", "threePtMade", "threePtAttempted",
    "freeThrowMade", "freeThrowAttempted", "defensiveRebounds", "offensiveRebounds",
    "potentialAssists",
)


def _parse_date(value: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _team_totals(team_name: str, players: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [row for row in players if row["teamName"] == team_name]
    result = {"teamName": team_name}
    for field in _TEAM_TOTAL_FIELDS:
        result[field] = sum(int(row.get(field, 0) or 0) for row in rows)
    return result


def create_match_from_draft(db: Session, draft: dict[str, Any]) -> Match:
    """在一个事务中创建比赛、两条球队汇总和全部球员统计。"""
    validation = validate_match_draft(draft)
    if validation["errors"]:
        raise ValueError("；".join(validation["errors"]))

    match_data = draft["match"]
    match = Match(
        matchDate=_parse_date(match_data.get("matchDate", "")),
        venue=match_data.get("venue") or None,
        teamAName=match_data["teamAName"],
        teamBName=match_data["teamBName"],
        teamAScore=match_data["teamAScore"],
        teamBScore=match_data["teamBScore"],
        createdAt=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(match)
    db.flush()

    players = draft["playerStats"]
    raw_team_stats = {row.get("teamName"): row for row in draft.get("teamStats") or []}
    for team_name in (match.teamAName, match.teamBName):
        totals = _team_totals(team_name, players)
        totals.update({key: value for key, value in raw_team_stats.get(team_name, {}).items() if key in totals})
        db.add(MatchTeamStat(matchId=match.matchId, **totals))

    for row in players:
        fields = {field: row.get(field, 0) for field in PLAYER_NUMERIC_FIELDS}
        fields.update({
            "usageRatePct": row.get("usageRatePct"),
            "trueShootingPct": row.get("trueShootingPct"),
        })
        db.add(MatchPlayerStat(
            matchId=match.matchId,
            teamName=row["teamName"],
            jerseyNumber=row.get("jerseyNumber") or None,
            playerName=row.get("playerName") or None,
            nameNeedsReview=1 if row.get("nameNeedsReview") else 0,
            **fields,
        ))
    db.commit()
    db.refresh(match)
    return match


def match_to_dict(match: Match) -> dict[str, Any]:
    return {
        "matchId": match.matchId,
        "matchDate": match.matchDate.isoformat() if match.matchDate else "",
        "venue": match.venue or "",
        "teamAName": match.teamAName,
        "teamBName": match.teamBName,
        "teamAScore": match.teamAScore,
        "teamBScore": match.teamBScore,
    }


def player_stat_to_dict(stat: MatchPlayerStat) -> dict[str, Any]:
    return {
        "id": stat.id,
        "matchId": stat.matchId,
        "teamName": stat.teamName,
        "jerseyNumber": stat.jerseyNumber or "",
        "playerName": stat.playerName or "",
        "nameNeedsReview": bool(stat.nameNeedsReview),
        **{field: getattr(stat, field) for field in PLAYER_NUMERIC_FIELDS},
        "usageRatePct": stat.usageRatePct,
        "trueShootingPct": stat.trueShootingPct,
    }


def build_official_stat_context(stat: MatchPlayerStat | None) -> str:
    """向报告/RAG 提供明确标记来源的单场技术统计摘要。"""
    if stat is None:
        return ""
    name = stat.playerName or (f"#{stat.jerseyNumber}" if stat.jerseyNumber else "该球员")
    return (
        "## 比赛技术统计（导入数据）\n"
        f"球员：{name}；球队：{stat.teamName}；得分：{stat.points}；篮板：{stat.rebounds}；"
        f"助攻：{stat.assists}；抢断：{stat.steals}；盖帽：{stat.blocks}；失误：{stat.turnovers}；"
        f"两分：{stat.twoPtMade}/{stat.twoPtAttempted}；三分：{stat.threePtMade}/{stat.threePtAttempted}；"
        f"罚球：{stat.freeThrowMade}/{stat.freeThrowAttempted}。\n"
        "上述为导入的比赛技术统计；跑动距离、速度、热图和空间结论来自视频分析，两类数据不得互相替代。"
    )


def append_official_stats_to_reports(report_dir: str, player_sections: list[str], team_summary: str) -> None:
    """将已关联的官方数据附在既有视频报告后，并明确区分数据来源。"""
    start_marker = "<!-- MATCH_STATS_START -->"
    end_marker = "<!-- MATCH_STATS_END -->"

    def replace_section(path: str, section: str) -> None:
        if not os.path.exists(path):
            return
        with open(path, encoding="utf-8") as file:
            content = file.read()
        if start_marker in content and end_marker in content:
            before = content.split(start_marker, 1)[0].rstrip()
            after = content.split(end_marker, 1)[1].lstrip()
            content = f"{before}\n\n{after}".rstrip()
        with open(path, "w", encoding="utf-8") as file:
            file.write(f"{content}\n\n{start_marker}\n{section}\n{end_marker}\n")

    if player_sections:
        player_path = os.path.join(report_dir, "Player.md")
        replace_section(player_path, "---\n\n" + "\n\n".join(player_sections))
    if team_summary:
        team_path = os.path.join(report_dir, "Team.md")
        replace_section(
            team_path,
            "---\n\n## 比赛技术统计（导入数据）\n"
            f"本场比分：{team_summary}\n\n"
            "本节来自用户导入的官方技术统计；视频空间数据仍以视频分析结果为准。",
        )


def refresh_task_official_stats_in_reports(db: Session, task: Task, report_dir: str) -> None:
    """按当前所有轨迹关联重建报告的官方统计小节，可在报告生成后反复调用。"""
    if not task.matchId:
        return
    stat_ids = [
        row[0] for row in db.query(Association.matchPlayerStatId).filter(
            Association.taskId == task.taskId,
            Association.matchPlayerStatId.isnot(None),
        ).all()
    ]
    stats = db.query(MatchPlayerStat).filter(
        MatchPlayerStat.matchId == task.matchId,
        MatchPlayerStat.id.in_(stat_ids),
    ).all() if stat_ids else []
    match = db.query(Match).filter(Match.matchId == task.matchId).first()
    if match:
        append_official_stats_to_reports(
            report_dir,
            [build_official_stat_context(stat) for stat in stats],
            f"{match.teamAName} {match.teamAScore} : {match.teamBScore} {match.teamBName}",
        )
