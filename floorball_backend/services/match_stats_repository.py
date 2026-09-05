"""比赛技术统计的数据库读写与报告上下文构建。"""

from __future__ import annotations

from datetime import date, datetime
import os
from typing import Any

from sqlalchemy.orm import Session

from models.match_stats import Match, MatchPlayerStat, MatchTeamStat
from models.association import Association
from models.annotation import Annotation
from models.need_annotation import NeedAnnotation
from models.player import Player
from models.player_results import PlayerResults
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


def get_or_create_player_profile(db: Session, player_name: str | None, team_name: str) -> Player | None:
    """按姓名与球队复用真实球员档案；匿名统计不创建无法辨识的全局球员。"""
    normalized_name = (player_name or "").strip()
    normalized_team = (team_name or "").strip()
    if not normalized_name:
        return None
    profile = db.query(Player).filter(
        Player.playerName == normalized_name,
        Player.teamName == normalized_team,
    ).first()
    if profile is None:
        profile = Player(
            playerName=normalized_name,
            teamName=normalized_team or None,
            playerRole=None,
            playerPhoto=None,
            videoUuids="[]",
        )
        db.add(profile)
        db.flush()
    return profile


def delete_match_center(db: Session, match_id: int) -> dict[str, Any]:
    """删除一场赛事的数据库记录，但保留磁盘上的原始视频与报告文件。"""
    match = db.query(Match).filter(Match.matchId == match_id).first()
    if match is None:
        return {"deleted": False, "taskIds": []}

    task_ids = [row[0] for row in db.query(Task.taskId).filter(Task.matchId == match_id).all()]
    player_ids = [row[0] for row in db.query(MatchPlayerStat.playerId).filter(
        MatchPlayerStat.matchId == match_id,
        MatchPlayerStat.playerId.isnot(None),
    ).all()]

    if task_ids:
        db.query(Annotation).filter(Annotation.taskId.in_(task_ids)).delete(synchronize_session=False)
        db.query(NeedAnnotation).filter(NeedAnnotation.taskId.in_(task_ids)).delete(synchronize_session=False)
        db.query(Association).filter(Association.taskId.in_(task_ids)).delete(synchronize_session=False)
        db.query(PlayerResults).filter(PlayerResults.taskId.in_(task_ids)).delete(synchronize_session=False)
        db.query(Task).filter(Task.taskId.in_(task_ids)).delete(synchronize_session=False)

    db.query(MatchPlayerStat).filter(MatchPlayerStat.matchId == match_id).delete(synchronize_session=False)
    db.query(MatchTeamStat).filter(MatchTeamStat.matchId == match_id).delete(synchronize_session=False)
    db.delete(match)
    db.flush()

    for player_id in set(player_ids):
        still_used = db.query(MatchPlayerStat.id).filter(MatchPlayerStat.playerId == player_id).first()
        if still_used is None:
            db.query(Player).filter(Player.playerId == player_id).delete(synchronize_session=False)

    db.commit()
    return {"deleted": True, "taskIds": task_ids}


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
        profile = get_or_create_player_profile(db, row.get("playerName"), row["teamName"])
        fields = {field: row.get(field, 0) for field in PLAYER_NUMERIC_FIELDS}
        fields.update({
            "usageRatePct": row.get("usageRatePct"),
            "trueShootingPct": row.get("trueShootingPct"),
        })
        db.add(MatchPlayerStat(
            matchId=match.matchId,
            playerId=profile.playerId if profile else None,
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
        "playerId": stat.playerId,
        "teamName": stat.teamName,
        "jerseyNumber": stat.jerseyNumber or "",
        "playerName": stat.playerName or "",
        "nameNeedsReview": bool(stat.nameNeedsReview),
        **{field: getattr(stat, field) for field in PLAYER_NUMERIC_FIELDS},
        "usageRatePct": stat.usageRatePct,
        "trueShootingPct": stat.trueShootingPct,
        "plusMinus": stat.plusMinus,
        "efficiency": stat.efficiency,
    }


def _task_to_dict(task: Task) -> dict[str, Any]:
    return {
        "taskId": task.taskId,
        "contestName": task.contestName or task.taskId,
        "status": task.status or "processing",
        "progress": task.progress or 0,
        "period": task.period,
        "periodLabel": f"第{task.period}节" if task.period in (1, 2, 3, 4) else "未指定片段",
    }


def _result_to_dict(result: PlayerResults | None) -> dict[str, Any] | None:
    if result is None:
        return None
    return {
        "taskId": result.taskId,
        "trackPath": result.trackPath,
        "heatMapPath": result.heatMapPath,
        "totalMovement": result.totalMovement,
        "changeDirectionTimes": result.changeDirectionTimes,
        "speedList": result.speedList,
        "accelerationList": result.accelerationList,
        "highIntensityRunningTime": result.highIntensityRunningTime,
        "turnTime": result.turnTime,
    }


def _video_context_for_match(db: Session, match_id: int) -> tuple[list[dict[str, Any]], dict[int, list[dict[str, Any]]]]:
    """返回比赛的视频任务和按单场统计行归组的人工关联/运动结果。"""
    tasks = db.query(Task).filter(Task.matchId == match_id).order_by(Task.taskTime.desc()).all()
    task_ids = [task.taskId for task in tasks]
    if not task_ids:
        return [], {}
    associations = db.query(Association).filter(
        Association.taskId.in_(task_ids),
        Association.matchPlayerStatId.isnot(None),
    ).all()
    results = db.query(PlayerResults).filter(PlayerResults.taskId.in_(task_ids)).all()
    result_map = {(result.playerId, result.taskId): result for result in results}
    task_map = {task.taskId: task for task in tasks}
    by_stat: dict[int, list[dict[str, Any]]] = {}
    for association in associations:
        task = task_map.get(association.taskId)
        if task is None or association.matchPlayerStatId is None:
            continue
        result = result_map.get((association.playerId, association.taskId)) if association.playerId else None
        by_stat.setdefault(association.matchPlayerStatId, []).append({
            "task": _task_to_dict(task),
            "trackId": association.trackId,
            "result": _result_to_dict(result),
        })
    return [_task_to_dict(task) for task in tasks], by_stat


def _video_status(task_rows: list[dict[str, Any]], links: list[dict[str, Any]]) -> str:
    if any(link["result"] is not None and link["task"]["status"] == "completed" for link in links):
        return "available"
    if links:
        return "pending_results"
    if task_rows:
        return "pending_association"
    return "none"


def _video_periods_and_summary(links: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """保留每节视频的独立来源，只累计可安全相加的运动指标。"""
    completed = [
        link for link in links
        if link["task"]["status"] == "completed" and link["result"] is not None
    ]
    completed.sort(key=lambda link: (
        link["task"]["period"] is None,
        link["task"]["period"] or 99,
        link["task"]["taskId"],
    ))
    included_periods = sorted({link["task"]["period"] for link in completed if link["task"]["period"] is not None})
    periods = [
        {
            **link,
            "period": link["task"]["period"],
            "periodLabel": link["task"]["periodLabel"],
        }
        for link in completed
    ]
    return periods, {
        "completedTaskCount": len(completed),
        "includedPeriods": included_periods,
        "totalMovement": round(sum((link["result"]["totalMovement"] or 0) for link in completed), 2),
        "changeDirectionTimes": sum((link["result"]["changeDirectionTimes"] or 0) for link in completed),
        "highIntensityRunningTime": round(sum((link["result"]["highIntensityRunningTime"] or 0) for link in completed), 2),
    }


def get_match_center_list(db: Session) -> list[dict[str, Any]]:
    """赛事列表：比赛基本信息和视频分析整体状态。"""
    matches = db.query(Match).order_by(Match.matchDate.desc(), Match.matchId.desc()).all()
    result: list[dict[str, Any]] = []
    for match in matches:
        tasks, _ = _video_context_for_match(db, match.matchId)
        completed = sum(1 for task in tasks if task["status"] == "completed")
        item = match_to_dict(match)
        item.update({
            "statsImported": True,
            "videoTaskCount": len(tasks),
            "completedVideoTaskCount": completed,
            "videoStatus": "completed" if completed else ("processing" if tasks else "none"),
        })
        result.append(item)
    return result


def get_match_center_detail(db: Session, match_id: int) -> dict[str, Any] | None:
    """赛事详情：官方统计与每行球员可用的视频分析状态。"""
    match = db.query(Match).filter(Match.matchId == match_id).first()
    if match is None:
        return None
    stats = db.query(MatchPlayerStat).filter(MatchPlayerStat.matchId == match_id).order_by(
        MatchPlayerStat.teamName, MatchPlayerStat.jerseyNumber, MatchPlayerStat.playerName
    ).all()
    team_stats = db.query(MatchTeamStat).filter(MatchTeamStat.matchId == match_id).all()
    tasks, links_by_stat = _video_context_for_match(db, match_id)
    player_rows: list[dict[str, Any]] = []
    for stat in stats:
        links = links_by_stat.get(stat.id, [])
        row = player_stat_to_dict(stat)
        row.update({
            "videoStatus": _video_status(tasks, links),
            "videoLinks": links,
        })
        row["videoPeriods"], row["videoSummary"] = _video_periods_and_summary(links)
        player_rows.append(row)
    return {
        "match": match_to_dict(match),
        "teamStats": [{field: getattr(team, field) for field in _TEAM_TOTAL_FIELDS + ("teamName", "trueShootingPct")} for team in team_stats],
        "players": player_rows,
        "videoTasks": tasks,
    }


def get_player_center_list(db: Session) -> list[dict[str, Any]]:
    """球员管理列表，仅显示至少有一条正式比赛统计的真实球员。"""
    profiles = db.query(Player).join(MatchPlayerStat, MatchPlayerStat.playerId == Player.playerId).distinct().all()
    rows: list[dict[str, Any]] = []
    for profile in profiles:
        stats = db.query(MatchPlayerStat).filter(MatchPlayerStat.playerId == profile.playerId).all()
        match_ids = {stat.matchId for stat in stats}
        dates = [db.query(Match.matchDate).filter(Match.matchId == stat.matchId).scalar() for stat in stats]
        total_points = sum(stat.points or 0 for stat in stats)
        rows.append({
            "playerId": profile.playerId,
            "playerName": profile.playerName,
            "teamName": profile.teamName or "",
            "nameNeedsReview": any(bool(stat.nameNeedsReview) for stat in stats),
            "matchCount": len(match_ids),
            "totalPoints": total_points,
            "averagePoints": round(total_points / len(match_ids), 1) if match_ids else 0,
            "latestMatchDate": max((value for value in dates if value), default=None).isoformat() if any(dates) else "",
        })
    return sorted(rows, key=lambda row: (row["latestMatchDate"], row["playerName"]), reverse=True)


def get_player_center_detail(db: Session, player_id: int) -> dict[str, Any] | None:
    profile = db.query(Player).filter(Player.playerId == player_id).first()
    if profile is None:
        return None
    stats = db.query(MatchPlayerStat).filter(MatchPlayerStat.playerId == player_id).all()
    matches = {match.matchId: match for match in db.query(Match).filter(Match.matchId.in_([stat.matchId for stat in stats] or [-1])).all()}
    total_points = sum(stat.points or 0 for stat in stats)
    total_rebounds = sum(stat.rebounds or 0 for stat in stats)
    total_assists = sum(stat.assists or 0 for stat in stats)
    games: list[dict[str, Any]] = []
    for stat in stats:
        match_detail = get_match_center_detail(db, stat.matchId)
        row = next((item for item in (match_detail or {}).get("players", []) if item["id"] == stat.id), player_stat_to_dict(stat))
        row["match"] = match_to_dict(matches[stat.matchId])
        games.append(row)
    games.sort(key=lambda row: row["match"]["matchDate"], reverse=True)
    count = len(games)
    return {
        "player": {"playerId": profile.playerId, "playerName": profile.playerName, "teamName": profile.teamName or ""},
        "summary": {
            "matchCount": count,
            "totalPoints": total_points,
            "totalRebounds": total_rebounds,
            "totalAssists": total_assists,
            "averagePoints": round(total_points / count, 1) if count else 0,
        },
        "games": games,
    }


def get_player_match_center_detail(db: Session, player_id: int, match_id: int) -> dict[str, Any] | None:
    detail = get_player_center_detail(db, player_id)
    if detail is None:
        return None
    game = next((row for row in detail["games"] if row["matchId"] == match_id), None)
    if game is None:
        return None
    return {"player": detail["player"], "summary": detail["summary"], "game": game}


def update_player_profile(
    db: Session,
    player_id: int,
    player_name: str,
    team_name: str,
    confirmed: bool = False,
) -> Player | None:
    """修正全局球员档案，不改写任一场比赛的原始技术统计行。"""
    profile = db.query(Player).filter(Player.playerId == player_id).first()
    if profile is None:
        return None
    normalized_name = (player_name or "").strip()
    if not normalized_name:
        raise ValueError("球员姓名不能为空")
    profile.playerName = normalized_name
    profile.teamName = (team_name or "").strip() or None
    if confirmed:
        db.query(MatchPlayerStat).filter(
            MatchPlayerStat.playerId == player_id,
        ).update({MatchPlayerStat.nameNeedsReview: 0}, synchronize_session=False)
    db.commit()
    db.refresh(profile)
    return profile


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


def build_task_official_stats_context(db: Session, task_id: str) -> str:
    """为最终报告模型构建本视频任务已人工关联的官方技术统计上下文。"""
    task = db.query(Task).filter(Task.taskId == task_id).first()
    if task is None or not task.matchId:
        return ""
    stat_ids = [row[0] for row in db.query(Association.matchPlayerStatId).filter(
        Association.taskId == task_id,
        Association.matchPlayerStatId.isnot(None),
    ).all()]
    if not stat_ids:
        return ""
    match = db.query(Match).filter(Match.matchId == task.matchId).first()
    stats = db.query(MatchPlayerStat).filter(
        MatchPlayerStat.matchId == task.matchId,
        MatchPlayerStat.id.in_(stat_ids),
    ).all()
    if match is None or not stats:
        return ""
    sections = [build_official_stat_context(stat) for stat in stats]
    return (
        "## 本视频已关联的官方比赛技术统计\n"
        f"本场比分：{match.teamAName} {match.teamAScore} : {match.teamBScore} {match.teamBName}\n\n"
        + "\n\n".join(sections)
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
