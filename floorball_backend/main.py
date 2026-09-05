import asyncio
import json
import logging
import os
import shutil
import tempfile
import uuid
from typing import Optional
from uuid import uuid4
from zipfile import ZipFile

import cv2
import torch  # 必须在 paddle 之前导入，否则 shm.dll 加载失败
from fastapi import BackgroundTasks, Body, Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session

from config import settings
from crud.association_crud import create_association, get_associations_by_playerId, update_association, delete_association
from crud.need_annotation_crud import get_annotations
from crud.player_results_crud import get_all_player_results, get_player_all_results, get_player_result, \
    sync_player_results_from_context
from crud.task_crud import delete_task, get_all_tasks, get_task, update_task
from models.annotation import Annotation
from models.association import Association
from models.base import Base, engine, SessionLocal
from models.match_stats import Match, MatchPlayerStat, MatchTeamStat
from models.need_annotation import NeedAnnotation
from models.player import Player
from models.task import Task
from mot_model.deploy.pptracking.python.mot_jde_infer import clean_filter_fill_save, generate_annotated_video
from services.annotation_manager import AnnotationManager
from services.association_database_action import generate_need_association_database, process_association_and_update_txt
from services.face_recognition_db import match_image
from services.player_data_manager import player_data_manager
from services.role_cluster import cluster_role_from_db
from services.task_manager import task_manager
from services.video_processor import generate_report_db, process_annotations, process_video
from services.camera_profile import list_camera_profiles
from services.homography import calibration_quality, parse_calibration
from services.camera_mode import normalize_camera_mode
from services.matching_candidates import select_matching_candidates
from services.match_stats import normalize_match_draft, parse_csv_bytes, validate_match_draft
from services.match_stats_repository import (
    create_match_from_draft,
    delete_match_center,
    get_match_center_detail,
    get_match_center_list,
    get_or_create_player_profile,
    get_player_center_detail,
    get_player_center_list,
    get_player_match_center_detail,
    update_player_profile,
    match_to_dict,
    player_stat_to_dict,
    refresh_task_official_stats_in_reports,
)
from services.match_stats_vision import image_to_draft

# 自动建表（仅首次运行时生效，不会覆盖已有表结构）
Base.metadata.create_all(bind=engine)

# Existing DBs may still have coordinates VARCHAR(100); widen for keyframe JSON
def _ensure_task_coordinates_column():
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "ALTER TABLE tasks MODIFY COLUMN coordinates TEXT NULL"
            )
            print("[OK] tasks.coordinates ensured as TEXT")
    except Exception as e:
        # Non-MySQL or already compatible — ignore
        print(f"[WARN] skip alter tasks.coordinates: {e}")

    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE tasks ADD COLUMN cameraMode VARCHAR(32) NULL")
    except Exception as e:
        # 已存在时不同 MySQL 版本的报错文本不同，继续执行默认值回填即可。
        print(f"[INFO] tasks.cameraMode column already present or cannot be added: {e}")
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "UPDATE tasks SET cameraMode = 'manual_keyframes' WHERE cameraMode IS NULL OR cameraMode = ''"
            )
    except Exception as e:
        print(f"[WARN] skip tasks.cameraMode default backfill: {e}")

    for statement, description in (
        ("ALTER TABLE tasks ADD COLUMN matchId INT NULL", "tasks.matchId"),
        ("ALTER TABLE tasks ADD COLUMN period INT NULL", "tasks.period"),
        ("ALTER TABLE associations ADD COLUMN matchPlayerStatId INT NULL", "associations.matchPlayerStatId"),
        ("ALTER TABLE associations MODIFY COLUMN playerId INT NULL", "associations.playerId nullable"),
        ("ALTER TABLE players ADD COLUMN teamName VARCHAR(128) NULL", "players.teamName"),
        ("ALTER TABLE match_player_stats ADD COLUMN playerId INT NULL", "match_player_stats.playerId"),
    ):
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql(statement)
                print(f"[OK] {description} ensured")
        except Exception as e:
            print(f"[INFO] {description} already present or cannot be changed: {e}")

_ensure_task_coordinates_column()


def _migrate_match_stat_player_profiles():
    """让已有官方统计拥有真实球员档案，并清理已确认的旧示例数据。"""
    db = SessionLocal()
    sample_names = {
        "Stephen Curry", "Kevin Durant", "LeBron James", "Jayson Tatum",
        "Luka Doncic", "Nikola Jokic", "Anthony Edwards", "Victor Wembanyama",
    }
    try:
        stats = db.query(MatchPlayerStat).filter(MatchPlayerStat.playerId.is_(None)).all()
        for stat in stats:
            profile = get_or_create_player_profile(db, stat.playerName, stat.teamName)
            if profile:
                stat.playerId = profile.playerId

        # 已通过单场统计关联的轨迹，同步指向真实球员档案。
        for association in db.query(Association).filter(Association.matchPlayerStatId.isnot(None)).all():
            stat = db.query(MatchPlayerStat).filter(MatchPlayerStat.id == association.matchPlayerStatId).first()
            if stat and stat.playerId:
                association.playerId = stat.playerId

        # 仅删除用户确认清理的固定示例球员及其孤立旧关联，不碰正式比赛数据。
        sample_players = db.query(Player).filter(Player.playerName.in_(sample_names)).all()
        sample_ids = [player.playerId for player in sample_players]
        if sample_ids:
            db.query(Association).filter(Association.playerId.in_(sample_ids)).delete(synchronize_session=False)
            from models.player_results import PlayerResults
            db.query(PlayerResults).filter(PlayerResults.playerId.in_(sample_ids)).delete(synchronize_session=False)
            db.query(Player).filter(Player.playerId.in_(sample_ids)).delete(synchronize_session=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        print(f"[WARN] match-stat player profile migration skipped: {exc}")
    finally:
        db.close()


_migrate_match_stat_player_profiles()

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 或者 ["http://localhost:5175"] 仅允许你的前端地址
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/results", StaticFiles(directory=settings.RESULT_DIR), name="results")
app.mount("/playerdatabase", StaticFiles(directory=os.path.join(settings.BASE_DIR, "playerdatabase")), name="playerdatabase")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

'''
上传视频
'''
@app.post("/api/upload")
async def upload_video(
        background_tasks: BackgroundTasks,
        video: UploadFile = File(...),
        margin: int = Form(...),         # 场地外扩边框宽度（像素）
        coordinates: str = Form(...),    # 场地四个角点/关键帧 JSON
        camera_id: Optional[str] = Form(None),  # 可选：固定机位棋盘格标定配置
        camera_mode: Optional[str] = Form(None),
        exclusion_zones: str = Form("[]"),  # 原始画面中的场外屏蔽多边形
        match_id: int = Form(...),
        period: int = Form(...),
        db: Session = Depends(get_db),
):
    try:
        camera_mode = normalize_camera_mode(camera_mode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if period not in (1, 2, 3, 4):
        raise HTTPException(status_code=422, detail="比赛节次只能是第一至第四节")
    if not db.query(Match).filter(Match.matchId == match_id).first():
        raise HTTPException(status_code=404, detail="Match not found")

    # 生成唯一任务ID
    task_id = str(uuid.uuid4())
    print(task_id)
    logging.info(task_id)


    # 保存上传的视频
    video_path = settings.upload_path(f"{task_id}.mp4")

    with open(video_path, "wb") as buffer:
        buffer.write(await video.read())

    # 用视频文件名（去掉扩展名）作为比赛名称，便于识别；无文件名时回退 task_id
    contest_name = ""
    if video.filename:
        contest_name = os.path.splitext(os.path.basename(video.filename))[0].strip()
    contest_name = contest_name or task_id

    # 初始化任务状态
    task_manager.create_task(task_id, video_path, margin, coordinates, contest_name, camera_mode, match_id, period)

    # 启动后台任务处理视频
    background_tasks.add_task(
        process_video,
        task_id,
        video_path,
        coordinates,  # 需转换为实际坐标格式（如JSON解析）
        margin,
        camera_id,
        exclusion_zones,
        camera_mode,
    )


    return JSONResponse(
        content={
            "taskId": task_id
        },
        status_code=200,
    )


@app.get("/api/camera-profiles")
async def get_camera_profiles():
    """列出可用于固定机位去畸变的本地标定配置。"""
    return {"profiles": list_camera_profiles()}


@app.post("/api/calibration/quality")
async def get_calibration_quality(calibration: dict = Body(...)):
    """在任务创建前评估篮球场多点标定的 RANSAC 内点与重投影误差。"""
    try:
        return calibration_quality(parse_calibration(json.dumps(calibration)))
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/matches/import-preview")
async def import_match_preview(file: UploadFile = File(...)):
    """解析比赛技术统计文件，仅返回草稿，绝不在该接口写库。"""
    filename = (file.filename or "").lower()
    content = await file.read()
    try:
        if filename.endswith(".csv"):
            raw_draft = parse_csv_bytes(content)
        elif filename.endswith((".png", ".jpg", ".jpeg", ".webp")):
            raw_draft = image_to_draft(content, file.content_type or "image/jpeg")
        elif filename.endswith((".xlsx", ".xls")):
            try:
                import pandas as pd
                rows = pd.read_excel(__import__("io").BytesIO(content)).fillna("").to_dict("records")
            except Exception as exc:
                raise ValueError(f"Excel 解析失败，请转存为 CSV 后导入：{exc}") from exc
            raw_draft = {"playerStats": rows}
        else:
            raise ValueError("仅支持 CSV、Excel 和图片格式的比赛技术统计")
        draft = normalize_match_draft(raw_draft)
        validation = validate_match_draft(draft)
        draft["warnings"] = list(dict.fromkeys([*draft.get("warnings", []), *validation["warnings"]]))
        return {"draft": draft, "errors": validation["errors"]}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/matches")
async def create_match(payload: dict = Body(...), db: Session = Depends(get_db)):
    """确认用户校对后的草稿并写入结构化比赛数据。"""
    draft = normalize_match_draft(payload)
    validation = validate_match_draft(draft)
    if validation["errors"]:
        return JSONResponse(status_code=422, content={"errors": validation["errors"], "warnings": validation["warnings"]})
    try:
        match = create_match_from_draft(db, draft)
        return {"match": match_to_dict(match), "warnings": validation["warnings"]}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/matches")
async def list_matches(db: Session = Depends(get_db)):
    return {"matches": get_match_center_list(db)}


@app.get("/api/matches/{match_id}/detail")
async def get_match_detail(match_id: int, db: Session = Depends(get_db)):
    detail = get_match_center_detail(db, match_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Match not found")
    return detail


@app.delete("/api/matches/{match_id}")
async def delete_match_detail(match_id: int, db: Session = Depends(get_db)):
    """删除赛事及其数据库关联；为防误删，原始视频与报告文件保留在磁盘。"""
    result = delete_match_center(db, match_id)
    if not result["deleted"]:
        raise HTTPException(status_code=404, detail="Match not found")
    for task_id in result["taskIds"]:
        task_manager.tasks.pop(task_id, None)
    return {"message": "Match deleted", "taskIds": result["taskIds"]}


@app.get("/api/matches/{match_id}/players")
async def get_match_players(match_id: int, db: Session = Depends(get_db)):
    match = db.query(Match).filter(Match.matchId == match_id).first()
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    stats = db.query(MatchPlayerStat).filter(MatchPlayerStat.matchId == match_id).order_by(
        MatchPlayerStat.teamName, MatchPlayerStat.jerseyNumber, MatchPlayerStat.playerName
    ).all()
    return {"match": match_to_dict(match), "players": [player_stat_to_dict(stat) for stat in stats]}


def _count_track_frames(task_id: str) -> dict[int, int]:
    """Count tracker rows per ID without persisting any image or binary data."""
    path = settings.result_path("data", task_id, "cropped_anno_filled.txt")
    counts: dict[int, int] = {}
    if not os.path.exists(path):
        return counts
    with open(path, encoding="utf-8") as file:
        for line in file:
            columns = line.strip().split(",")
            if len(columns) < 2:
                continue
            try:
                track_id = int(float(columns[1]))
            except ValueError:
                continue
            counts[track_id] = counts.get(track_id, 0) + 1
    return counts


def _result_static_url(path: str | None) -> str:
    """Convert a local result file into the existing /results static URL."""
    if not path:
        return ""
    normalized = path.replace("\\", "/")
    marker = "/results/"
    return "/results/" + normalized.split(marker, 1)[1] if marker in normalized else path


@app.get("/api/task/{task_id}/matching")
async def get_task_matching(task_id: str, db: Session = Depends(get_db)):
    """Return the simple left-track / right-roster data for one selected match period."""
    task = db.query(Task).filter(Task.taskId == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.matchId is None or task.period not in (1, 2, 3, 4):
        raise HTTPException(status_code=400, detail="该任务缺少赛事或节次，无法进行球员配对")

    match = db.query(Match).filter(Match.matchId == task.matchId).first()
    stats = db.query(MatchPlayerStat).filter(
        MatchPlayerStat.matchId == task.matchId
    ).order_by(MatchPlayerStat.teamName, MatchPlayerStat.jerseyNumber, MatchPlayerStat.playerName).all()
    if match is None or not stats:
        raise HTTPException(status_code=404, detail="未找到该场比赛的球员名单")

    # Cluster once, then take one crop for every Track.  The selector keeps at
    # most as many tracks as the official roster, avoiding a wall of fragments.
    cluster_role_from_db(db, task_id)
    annotations = db.query(NeedAnnotation).filter(
        NeedAnnotation.taskId == task_id
    ).order_by(NeedAnnotation.frameId, NeedAnnotation.annotationId).all()
    candidates = select_matching_candidates(annotations, _count_track_frames(task_id), len(stats))
    associations = db.query(Association).filter(Association.taskId == task_id).all()
    associations_by_track = {association.trackId: association for association in associations}
    for candidate in candidates:
        association = associations_by_track.get(candidate["trackId"])
        candidate["trackImage"] = _result_static_url(candidate["trackImage"])
        candidate["matchPlayerStatId"] = association.matchPlayerStatId if association else None

    return {
        "taskId": task_id,
        "match": match_to_dict(match),
        "period": task.period,
        "tracks": candidates,
        "players": [player_stat_to_dict(stat) for stat in stats],
    }


@app.get("/api/player-profiles")
async def get_players_center(db: Session = Depends(get_db)):
    return {"players": get_player_center_list(db)}


@app.get("/api/player-profiles/{player_id}")
async def get_player_center(player_id: int, db: Session = Depends(get_db)):
    detail = get_player_center_detail(db, player_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Player not found")
    return detail


@app.put("/api/player-profiles/{player_id}")
async def edit_player_center(player_id: int, payload: dict = Body(...), db: Session = Depends(get_db)):
    try:
        profile = update_player_profile(
            db,
            player_id,
            payload.get("playerName", ""),
            payload.get("teamName", ""),
            bool(payload.get("confirmed", False)),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if profile is None:
        raise HTTPException(status_code=404, detail="Player not found")
    return {
        "playerId": profile.playerId,
        "playerName": profile.playerName,
        "teamName": profile.teamName or "",
        "nameNeedsReview": bool(
            db.query(MatchPlayerStat.id).filter(
                MatchPlayerStat.playerId == profile.playerId,
                MatchPlayerStat.nameNeedsReview == 1,
            ).first()
        ),
    }


@app.get("/api/player-profiles/{player_id}/matches/{match_id}")
async def get_player_match_center(player_id: int, match_id: int, db: Session = Depends(get_db)):
    detail = get_player_match_center_detail(db, player_id, match_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Player match data not found")
    return detail


@app.post("/api/task/{task_id}/match")
async def set_task_match(task_id: str, payload: dict = Body(...), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.taskId == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    match_id = payload.get("matchId")
    period = payload.get("period")
    if match_id is not None and not db.query(Match).filter(Match.matchId == match_id).first():
        raise HTTPException(status_code=404, detail="Match not found")
    if period is not None and period not in (1, 2, 3, 4):
        raise HTTPException(status_code=422, detail="比赛节次只能是第一至第四节")
    if match_id is not None and period is None:
        raise HTTPException(status_code=422, detail="关联赛事后请指定视频所属节次")
    task.matchId = match_id
    task.period = period
    db.commit()
    return {"taskId": task_id, "matchId": task.matchId, "period": task.period}


@app.post("/api/task/{task_id}/track-match-player")
async def associate_track_match_player(task_id: str, payload: dict = Body(...), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.taskId == task_id).first()
    if not task or not task.matchId:
        raise HTTPException(status_code=400, detail="请先为该视频任务关联一场比赛")
    track_id = payload.get("trackId")
    stat_id = payload.get("matchPlayerStatId")
    stat = db.query(MatchPlayerStat).filter(
        MatchPlayerStat.id == stat_id, MatchPlayerStat.matchId == task.matchId
    ).first()
    if track_id is None or not stat:
        raise HTTPException(status_code=422, detail="轨迹或本场球员统计无效")
    occupied = db.query(Association).filter(
        Association.taskId == task_id,
        Association.matchPlayerStatId == stat.id,
        Association.trackId != int(track_id),
    ).first()
    if occupied:
        raise HTTPException(status_code=409, detail="该球员已配对到左侧另一张视频图片，请先取消原配对")
    association = db.query(Association).filter(
        Association.taskId == task_id, Association.trackId == int(track_id)
    ).first()
    if association is None:
        association = Association(taskId=task_id, trackId=int(track_id), playerId=None)
        db.add(association)
    association.matchPlayerStatId = stat.id
    association.playerId = stat.playerId
    db.commit()
    return {"taskId": task_id, "trackId": association.trackId, "matchPlayerStatId": association.matchPlayerStatId}


@app.post("/api/task/{task_id}/finalize-matching")
async def finalize_task_matching(task_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Start reporting only after real players have been paired to this task's tracks."""
    task = db.query(Task).filter(Task.taskId == task_id).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.matchId is None or task.period not in (1, 2, 3, 4):
        raise HTTPException(status_code=400, detail="请先选择赛事和视频所属节次")
    if not db.query(Association).filter(
        Association.taskId == task_id,
        Association.matchPlayerStatId.isnot(None),
    ).first():
        raise HTTPException(status_code=422, detail="请至少完成一组左侧视频图片与右侧本场球员的配对")
    if task.status == "generating_report":
        return {"taskId": task_id, "status": task.status}

    task.status = "generating_report"
    task.progress = 0
    db.commit()
    if task_id in task_manager.tasks:
        task_manager.tasks[task_id]["status"] = "generating_report"
        task_manager.tasks[task_id]["progress"] = 0.0
    background_tasks.add_task(generate_report_db, task_id)
    return {"taskId": task_id, "status": "generating_report"}

@app.get("/api/status/{task_id}")
async def get_status(task_id: str):
    task = task_manager.get_task(task_id)
    if task== None:
        return JSONResponse(status_code=404, content={"message": "Task not found"})
    return {
        "status": task.status,
        "progress": task.progress,
        "currentFrame": task.currentFrame,
        "cameraMode": task.cameraMode or "manual_keyframes",
        "error": task_manager.tasks.get(task_id, {}).get("error"),
    }


@app.get("/api/fetchresult/{task_id}")
async def fetch_result(task_id: str):
    task = task_manager.get_task(task_id)
    if task.status != "completed":
        return JSONResponse(status_code=400, content={"message": "Task not completed"})

    return {
        "video": f"/results/{task_id}/processed_video.mp4",
        "report": f"/results/{task_id}/report.md"
    }



@app.get("/api/report/ready/{task_id}")
async def report_ready(task_id: str):
    file1_path = settings.result_path("reports", task_id, "Player.md")
    file2_path = settings.result_path("reports", task_id, "Team.md")
    task = task_manager.get_task(task_id)
    status = task.status if task else None
    ready = os.path.exists(file1_path) and os.path.exists(file2_path)
    return {
        "ready": ready,
        "status": status,
        "failed": not ready and status == "report_failed",
    }


@app.get("/api/download/pdf/{id}")
async def download_pdf(id: str):
    report_dir = settings.result_path("reports", id)
    file1_path = os.path.join(report_dir, "Player.md")
    file2_path = os.path.join(report_dir, "Team.md")
    imgs_dir = settings.result_path("imgs", id)

    if not os.path.exists(file1_path) or not os.path.exists(file2_path):
        raise HTTPException(status_code=404, detail="One or more files not found")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as tmpzip:
        zip_filename = tmpzip.name
        with ZipFile(zip_filename, 'w') as zipf:
            for report_name in ("Player.md", "Team.md"):
                report_path = os.path.join(report_dir, report_name)
                if os.path.exists(report_path):
                    arcname = os.path.join("reports", id, report_name).replace("\\", "/")
                    zipf.write(report_path, arcname)

            if os.path.isdir(imgs_dir):
                for root, _, files in os.walk(imgs_dir):
                    for filename in files:
                        if not filename.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")):
                            continue
                        abs_path = os.path.join(root, filename)
                        rel_path = os.path.relpath(abs_path, settings.RESULT_DIR).replace("\\", "/")
                        zipf.write(abs_path, rel_path)

    return FileResponse(zip_filename, media_type="application/zip", filename=f"{id}_files.zip")


# 获取所有player数据
@app.get("/api/playerdata")
async def get_player_data():
    return player_data_manager.get_all_players()

@app.get("/api/playerdata/{player_id}")
async def get_player(player_id: int):
    if player_id != 'null':
        player = player_data_manager.get_player(player_id)
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found")
    return player

@app.post("/api/playerdata/")
async def add_player(player_name: str = Form(...),
                     player_role: str = Form(...),
                     video_uuids: Optional[str] = Form("[]"),  # 默认值为 "[]"
                     player_photo: Optional[UploadFile] = File(None)  # 默认值为 None
                     ):
    video_uuids_list = json.loads(video_uuids)

    # 生成唯一文件名
    file_name = f"{uuid4().hex}{player_name}.jpg"
    file_path = os.path.join(settings.BASE_DIR,"playerdatabase/photos", file_name)

    # 保存图片文件
    print(file_path)
    print(player_photo)

    if player_photo is not None:
        with open(file_path, "wb") as file:
            content = await player_photo.read()
            file.write(content)
    else:
        file_path = ""
    # 调用 PlayerDataManager 的 add_player 方法，保存图片路径

    player_id = player_data_manager.add_player(
        player_name=player_name,
        player_image=file_path,  # 保存图片文件的路径
        player_role=player_role,
        video_uuids=video_uuids_list
    )
    return {"player_id": player_id}

@app.delete("/api/playerdata/{player_id}")
async def delete_player(player_id: int):
    try:
        player_data_manager.delete_player(player_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Player not found")
    return {"detail": "Player deleted successfully"}


@app.put("/api/playerdata/{playerId}")
async def update_player(
        playerId: int,
        playerName: Optional[str] = Form(None),
        playerRole: Optional[str] = Form(None),
        videoUuids: Optional[str] = Form("[]"),  # 默认值为 "[]"
        playerPhoto: Optional[UploadFile] = File(None)  # 默认值为 None
):
    # video_uuids_list = json.loads(videoUuids)
    video_uuids_list = videoUuids

    file_path = ""
    if playerPhoto is not None:
        # 生成唯一文件名
        file_name = f"{uuid4().hex}{playerName}.jpg"
        file_path = os.path.join(settings.BASE_DIR, "playerdatabase/photos", file_name)

        # 保存图片文件
        with open(file_path, "wb") as file:
            content = await playerPhoto.read()
            file.write(content)

    # 调用 PlayerDataManager 的 update_player 方法，更新玩家信息
    player_data_manager.update_player(
        player_id=playerId,
        player_name=playerName,
        player_photo=file_path if playerPhoto else None,  # 只有提供新照片时才更新路径
        player_role=playerRole,
        video_uuids=video_uuids_list
    )

    return {"message": "Player updated successfully"}


@app.get("/api/task/{task_id}/annotations")
async def get_annotation(task_id: str, db: Session = Depends(get_db)):
    """获取当前需要标注的项"""
    # 分配角色
    cluster_role_from_db(db, task_id)

    annotations = get_annotations(db , task_id)
    if not annotations:
        raise HTTPException(status_code=404, detail="No annotations found")

    # 生成 JSON 结构
    response_data = {
        "total_annotations": len(annotations),
        "annotations": {}
    }
    # 初始化 AnnotationManager
    annotation_manager = AnnotationManager(task_id=task_id)

    for index, a in enumerate(annotations):
        response_data["annotations"][str(a.annotationId)] = {
            "frame_id": a.frameId,
            "track_id": a.trackId,
            "tlwh": a.tlwh,  # 直接存储 JSON 格式的 tlwh
            "frame_path": a.framePath,
            "target_image_path": a.targetImagePath,
            "role_predict": a.predict_role,
            "status": a.status
        }
        result = {"action": "keep_new", "assigned_track_id": None, "role": a.predict_role}
        annotation_manager.upload_annotation(str(a.annotationId), result)
        # time.sleep(0.1)
    return response_data


# 定义 Pydantic 模型用于解析 JSON Body
class AnnotationUpdate(BaseModel):
    action: Optional[str] = 'keep_new'
    assigned_track_id: Optional[int] = None
    role: Optional[str] = None

@app.put("/api/task/{task_id}/annotations/{key}")
def upload_annotation(
    task_id: str,
    key: str,
    data: Optional[AnnotationUpdate] = Body(None)  # 让 FastAPI 解析 JSON 请求体，默认为 None
):
    """提交标注结果"""
    # 初始化 AnnotationManager
    annotation_manager = AnnotationManager(task_id=task_id)
    # 更新标注结果
    result = {"action": data.action, "assigned_track_id": data.assigned_track_id, "role": data.role}
    update_result = annotation_manager.upload_annotation(key, result)

    if not update_result:
        raise HTTPException(status_code=404, detail="Annotation not found")
    return {"message": "Annotation updated successfully"}

@app.post("/api/task/{task_id}/complete_annotation")
async def complete_annotation(task_id: str, background_tasks: BackgroundTasks):
    """兼容旧接口：仅整理轨迹，报告必须由配对确认接口显式启动。"""
    """
    标注完成后，处理 cropped_anno.txt 并生成 cleaned 和 filled 文件。
    """
    try:
        cropped_anno_cleaned_file = await asyncio.to_thread(process_annotations, task_id)
        await asyncio.to_thread(clean_filter_fill_save, cropped_anno_cleaned_file)
        # 生成视频
        video_path = settings.result_path("videos", task_id, "bordered_video.mp4")
        background_tasks.add_task(generate_annotated_video, task_id, video_path)
        db = SessionLocal()
        try:
            task = db.query(Task).filter(Task.taskId == task_id).first()
            if task:
                task.status = "awaiting_matching"
                task.progress = 100
                db.commit()
        finally:
            db.close()
        if task_id in task_manager.tasks:
            task_manager.tasks[task_id]["status"] = "awaiting_matching"
            task_manager.tasks[task_id]["progress"] = 100.0
        return {"message": "Annotation processing completed. Please match video tracks to this match's players."}

    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/task/{task_id}/need_association_database")
async def get_need_association_database(task_id: str,target_team: Optional[str] = Form(None) ,db: Session = Depends(get_db)):
    """
    获取 `need_association_database.json`，返回需要关联数据库的角色列表。
    """
    need_association_data = generate_need_association_database(task_id)

    # 读取数据库 player 数据
    player_data = player_data_manager.get_all_players()
    # 生成图像路径 -> playerId 映射
    known_image_map = {player["playerPhoto"]: player["playerId"] for player in player_data if player["playerPhoto"]}

    # 按照role["role"]划分为两个列表，分别是Red Player和Blue Player
    red_player_list = []
    blue_player_list = []
    for role in need_association_data["unassigned_roles"]:
        # 初始化 predict_player_id 和 similarity
        role["predict_player_id"] = None
        role["similarity"] = None

        if role["role"] == "Red Player":
            red_player_list.append(role)
        elif role["role"] == "Blue Player":
            blue_player_list.append(role)
    # 为每个角色匹配数据库中的 player_id，red_player_list和blue_player_list分别匹配
    if target_team == "Red":
        for role in red_player_list:
            track_image_path = role["target_image_path"]
            best_match, best_score = match_image(track_image_path, list(known_image_map.keys()))

            print(f"best_match: {best_match}, best_score: {best_score}")

            if best_score < 0.5 :
                role["predict_player_id"] = None
                role["similarity"] = None
            else:
                role["predict_player_id"] = known_image_map[best_match]
                role["similarity"] = float(best_score)
        # 两两比较，如果有相同的playerId，选择相似度最高的
        for role in red_player_list:
            if role["predict_player_id"] is not None:
                for role2 in red_player_list:
                    if role2["predict_player_id"] is not None and role["predict_player_id"] == role2["predict_player_id"]:
                        if role["similarity"] < role2["similarity"]:
                            role["predict_player_id"] = None
                            role["similarity"] = -1
                            break
    elif target_team == "Blue":
        for role in blue_player_list:
            track_image_path = role["target_image_path"]
            best_match, best_score = match_image(track_image_path, list(known_image_map.keys()))

            print(f"best_match: {best_match}, best_score: {best_score}")

            if best_score < 0.5 :
                role["predict_player_id"] = None
                role["similarity"] = None
            else:
                role["predict_player_id"] = known_image_map[best_match]
                role["similarity"] = float(best_score)
        for role in blue_player_list:
            if role["predict_player_id"] is not None:
                for role2 in blue_player_list:
                    if role2["predict_player_id"] is not None and role["predict_player_id"] == role2["predict_player_id"]:
                        if role["similarity"] < role2["similarity"]:
                            role["predict_player_id"] = None
                            role["similarity"] = -1
                            break

    # 默认使用这些预测playerId和trackId进行数据库关联，用户可以手动修改关联表。
    for role in need_association_data["unassigned_roles"]:
        # 如果role["predict_player_id"]存在
        if role["predict_player_id"] is not None:
            await associate_database(task_id, role["track_id"], role["predict_player_id"], db)
            await update_player_uuid(role["predict_player_id"], db)

    return need_association_data

# 根据association database更新player的uuid
@app.post("/api/task/{task_id}/update_player_uuid")
async def update_player_uuid(player_id: int, db: Session = Depends(get_db)):
    # 只要taskId列，转换成列表
    uuids = [a.taskId for a in get_associations_by_playerId(db, player_id)]
    print('update uuids',player_id, uuids)
    player_data_manager.update_player(
        player_id=player_id,
        video_uuids=uuids
    )
    return {"message": "Player UUIDs updated successfully"}


@app.get("/api/task/{task_id}/association_table")
async def get_association_table(task_id: str, db: Session = Depends(get_db)):
    """
    返回「球员匹配对照表」数据：
    - 遍历 annotations 表里 action == "keep_new" 的所有 track
    - 关联到当前 associations 表里的 player_id（如果有）
    - 每个 track 对应 video_uuids 列表中匹配的照片
    - 返回前端表格所需的全部字段
    """
    from models.annotation import Annotation
    from models.player import Player

    # 1. 取出所有"有效"标注（keep_new 才需要匹配）
    annotations = db.query(Annotation).filter(
        Annotation.taskId == task_id,
        Annotation.action == "keep_new"
    ).all()

    # 2. 取出该任务已有的关联
    associations = db.query(Association).filter(Association.taskId == task_id).all()
    track_to_player = {a.trackId: a.playerId for a in associations}
    track_to_match_stat = {a.trackId: a.matchPlayerStatId for a in associations}
    match_stat_map = {}
    task = db.query(Task).filter(Task.taskId == task_id).first()
    if task and task.matchId:
        match_stat_map = {
            stat.id: stat for stat in db.query(MatchPlayerStat).filter(
                MatchPlayerStat.matchId == task.matchId
            ).all()
        }

    # 3. 取出所有球员
    players = db.query(Player).all()
    player_map = {p.playerId: {
        "playerId": p.playerId,
        "playerName": p.playerName,
        "playerPhoto": p.playerPhoto,
        "playerRole": p.playerRole,
    } for p in players}

    # 4. 拼出每一行
    def to_relative_url(path: str) -> str:
        r"""把 D:\xxx\floorball_backend\results\imgs\task_id\file.jpg 转换为 /imgs/task_id/file.jpg"""
        if not path:
            return ""
        norm = path.replace("\\", "/")
        marker = "/results/"
        if marker in norm:
            return "/results/" + norm.split(marker, 1)[1]
        return path

    rows = []
    for ann in annotations:
        track_id_for_lookup = track_to_player.get(ann.trackId)
        matched_player = player_map.get(track_id_for_lookup) if track_id_for_lookup else None
        matched_stat = match_stat_map.get(track_to_match_stat.get(ann.trackId))

        rows.append({
            "annotationId": ann.annotationId,
            "trackId": ann.trackId,
            "frameId": ann.frameId,
            "role": ann.role,
            "trackImage": to_relative_url(ann.targetImagePath),
            "frameImage": to_relative_url(ann.framePath),
            "tlwh": ann.tlwh,
            "matchedPlayerId": matched_player["playerId"] if matched_player else None,
            "matchedPlayerName": matched_player["playerName"] if matched_player else None,
            "matchedPlayerPhoto": matched_player["playerPhoto"] if matched_player else None,
            "matchedPlayerRole": matched_player["playerRole"] if matched_player else None,
            "isMatched": matched_player is not None,
            "matchPlayerStatId": matched_stat.id if matched_stat else None,
            "matchStatPlayerName": matched_stat.playerName if matched_stat else None,
            "matchStatTeamName": matched_stat.teamName if matched_stat else None,
        })

    return {
        "task_id": task_id,
        "rows": rows,
        "all_players": list(player_map.values()),
        "matchId": task.matchId if task else None,
    }


@app.delete("/api/task/{task_id}/association/{track_id}")
async def delete_association_api(task_id: str, track_id: int, db: Session = Depends(get_db)):
    """取消某个 track 的球员关联（前端对照表「清空」按钮）"""
    existing = db.query(Association).filter(
        Association.taskId == task_id,
        Association.trackId == track_id
    ).first()
    if existing:
        delete_association(db, existing.id)
    return {"message": "Association deleted"}


@app.post("/api/task/{task_id}/associate_database")
async def associate_database(task_id: str, track_id: str = Form(...), player_id: str = Form(...),db: Session = Depends(get_db)):
    """
        关联数据库，将 `track_id` 绑定到 `player_id` 并存入 `associations` 表。
        - 如果 `track_id` 之前已经关联过，则更新 `player_id`
        - 如果 `track_id` 之前没有关联，则创建新的关联
        """

    # 查询是否已有该 `track_id` 关联
    existing_association = db.query(Association).filter(
        Association.taskId == task_id,
        Association.trackId == track_id
    ).first()

    if existing_association:
        # 更新已有关联
        update_association(db, existing_association.id, player_id)
        return {"message": "Association updated successfully", "association_id": existing_association.id}
    else:
        # 创建新的关联
        new_association = create_association(db, task_id, track_id, player_id)
        return {"message": "Association created successfully", "association_id": new_association.id}

@app.post("/api/task/{task_id}/add_player_results")
async def add_player_results(task_id: str, db: Session = Depends(get_db)):
    synced = sync_player_results_from_context(db, task_id)
    if synced == 0:
        return JSONResponse(
            status_code=404,
            content={"message": "未找到可同步的数据，请先完成球员关联并等待报告生成"},
        )
    return {"message": "Player results synced", "count": synced}


@app.post("/api/task/{task_id}/complete_association")
async def process_association_and_update_txt_api(task_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    更新 `cropped_anno_filled.txt` 中的 `track_id`，将其映射到数据库中的 `player_id`。
    """
    try:
        process_association_and_update_txt(task_id)
        sync_player_results_from_context(db, task_id)
        # 生成视频
        video_path = settings.result_path("videos", task_id, "bordered_video.mp4")
        background_tasks.add_task(
            generate_annotated_video,
            task_id,
            video_path,
            filled_anno_file='cropped_anno_filled_associate.txt',
        )

        return {"message": "✅ Successfully processed association and updated txt file."}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/task/{task_id}/frame/{frame_number}")
async def get_video_frame(task_id: str, frame_number: int, db: Session = Depends(get_db)):
    """
    获取任务的原始视频第 `frame_number` 帧，并返回图片文件
    """
    # 查询 `taskId` 对应的原始视频路径
    task = db.query(Task).filter(Task.taskId == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    video_path = task.videoPath  # 确保 `tasks` 表中有 `videoPath` 字段
    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail="Video file not found")

    # 读取视频
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise HTTPException(status_code=500, detail="Failed to open video")

    # 获取视频总帧数
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if frame_number < 0 or frame_number >= total_frames:
        raise HTTPException(status_code=400, detail=f"Frame number out of range (0-{total_frames-1})")

    # 设置读取帧
    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
    ret, frame = cap.read()
    cap.release()

    if not ret:
        raise HTTPException(status_code=500, detail="Failed to read frame")

    # 保存临时图片
    path = settings.result_path("imgs", task_id)
    os.makedirs(path, exist_ok=True)
    frame_path = os.path.join(path, f"raw_frame_{frame_number}.jpg")
    cv2.imwrite(frame_path, frame)

    return {"task_id":task_id,"frame_number":frame_number,"frame_path": frame_path}

# 任务管理
@app.get("/api/tasks")
async def get_all_tasks_api(db: Session = Depends(get_db)):
    """
    获取所有任务
    """
    return get_all_tasks(db)

@app.get("/api/task/{task_id}")
async def get_task_api(task_id: str, db: Session = Depends(get_db)):
    """
    获取指定任务
    """
    task = get_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    return task

@app.delete("/api/task/{task_id}")
async def delete_task_api(task_id: str, db: Session = Depends(get_db)):
    """
    删除任务及其关联数据、本地文件
    """
    task = delete_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    for sub in ("data", "imgs", "videos", "reports"):
        task_dir = settings.result_path(sub, task_id)
        if os.path.isdir(task_dir):
            shutil.rmtree(task_dir, ignore_errors=True)

    upload_file = settings.upload_path(f"{task_id}.mp4")
    if os.path.isfile(upload_file):
        os.remove(upload_file)

    if task_id in task_manager.tasks:
        del task_manager.tasks[task_id]

    return {"message": "Task deleted successfully"}

@app.put("/api/task/{taskId}")
async def update_task_api(
    taskId: str,
    videoPath: Optional[str] = Form(None),
    status: Optional[str] = Form(None),
    progress: Optional[int] = Form(None),
    currentFrame: Optional[int] = Form(None),
    resultPath: Optional[str] = Form(None),
    contestName: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    update_task(db, taskId, videoPath, status, progress, currentFrame, resultPath, contestName)
    return {"message": "Task updated successfully"}


def _serialize_player_result(r):
    """将 player_results ORM 对象序列化为 API 响应 dict"""
    return {
        "player_id": r.playerId,
        "task_id": r.taskId,
        "track_path": r.trackPath,
        "total_movement": r.totalMovement,
        "change_direction_times": r.changeDirectionTimes,
        "speed_list": r.speedList,
        "acceleration_list": r.accelerationList,
        "high_intensity_running_time": r.highIntensityRunningTime,
        "heat_map_path": r.heatMapPath,
        "turn_time": r.turnTime,
    }


@app.get("/api/player/{player_id}/task/{task_id}")
async def get_player_result_api(player_id: int, task_id: str, db: Session = Depends(get_db)):
    """获取指定运动员的特定比赛数据"""
    result = get_player_result(db, player_id, task_id)
    if not result:
        raise HTTPException(status_code=404, detail="Player result not found")
    return _serialize_player_result(result)


@app.get("/api/players/results")
async def get_all_player_results_api(db: Session = Depends(get_db)):
    """获取所有运动员的比赛数据"""
    return [_serialize_player_result(r) for r in get_all_player_results(db)]


@app.get("/api/player/{player_id}/results")
async def get_player_all_results_api(player_id: int, db: Session = Depends(get_db)):
    """获取某个运动员的所有比赛数据"""
    return [_serialize_player_result(r) for r in get_player_all_results(db, player_id)]


# ========== AI Provider 管理 ==========

class ProviderConfig(BaseModel):
    name: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None


class ProviderListUpdate(BaseModel):
    providers: list[ProviderConfig]
    active: str


class ProviderTestRequest(BaseModel):
    name: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None


@app.get("/api/settings/ai-providers")
async def get_ai_providers():
    """返回所有 AI provider 配置（key 脱敏）及当前激活项"""
    return {
        "providers": settings.get_providers(),
        "active": settings._active_provider,
    }


@app.put("/api/settings/ai-providers")
async def update_ai_providers(data: ProviderListUpdate):
    """更新 AI provider 运行时配置及激活选择"""
    providers_dict = [p.model_dump(exclude_none=True) for p in data.providers]
    settings.update_providers(providers_dict, data.active)
    return {"message": "AI providers updated"}


@app.delete("/api/settings/ai-providers/{name}")
async def delete_ai_provider(name: str):
    """删除自定义 AI provider"""
    if not settings.remove_provider(name):
        raise HTTPException(
            status_code=404 if not settings._is_builtin(name) else 400,
            detail="Cannot remove built-in provider" if settings._is_builtin(name) else "Provider not found",
        )
    return {"message": f"Provider '{name}' removed"}


@app.post("/api/settings/ai-providers/test")
async def test_ai_provider(data: ProviderTestRequest):
    """测试 AI provider 连接"""
    provider_config = settings.get_provider(data.name) or {}
    api_key = data.api_key or provider_config.get("api_key", "")
    base_url = data.base_url or provider_config.get("base_url", "")
    model = data.model or provider_config.get("model", "")

    if not api_key:
        raise HTTPException(status_code=400, detail="No API key configured for testing")

    try:
        from openai import OpenAI
        client = OpenAI(base_url=base_url, api_key=api_key)
        client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "test"}],
            max_tokens=1,
        )
        return {"success": True, "message": "Connection successful"}
    except Exception as e:
        error_msg = str(e)
        if "401" in error_msg or "Unauthorized" in error_msg or "Authentication" in error_msg:
            detail = "Authentication failed: Invalid API key"
        elif "404" in error_msg or "Not Found" in error_msg:
            detail = f"Invalid endpoint: {base_url}"
        elif "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
            detail = "Connection timed out"
        else:
            detail = error_msg
        return {"success": False, "message": detail}


# ========== 阿里云 DashScope/MaaS 配置管理 ==========

class AliyunConfigUpdate(BaseModel):
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    vl_model: Optional[str] = None
    llm_model: Optional[str] = None
    report_model: Optional[str] = None
    embed_model: Optional[str] = None


@app.get("/api/settings/aliyun")
async def get_aliyun_config():
    """返回阿里云 RAG 配置（key 脱敏）"""
    return settings.get_aliyun_config()


@app.put("/api/settings/aliyun")
async def update_aliyun_config(data: AliyunConfigUpdate):
    """更新阿里云配置：写入 os.environ（立即生效）并持久化到 .env"""
    try:
        settings.save_aliyun_config(data.model_dump(exclude_none=True))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存阿里云配置失败: {e}")
    return settings.get_aliyun_config()


@app.post("/api/settings/aliyun/test")
async def test_aliyun(data: AliyunConfigUpdate):
    """测试阿里云连接：用 base_url + key 调一次 chat 探针"""
    base_url = data.base_url or settings.ALIYUN_BASE_URL
    api_key = data.api_key or settings.ALIYUN_API_KEY
    model = data.llm_model or settings.ALIYUN_LLM_MODEL  # 用快的文本模型做探针

    if not api_key:
        raise HTTPException(status_code=400, detail="No API key configured for testing")

    try:
        from openai import OpenAI
        client = OpenAI(base_url=base_url, api_key=api_key)
        client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "test"}],
            max_tokens=1,
        )
        return {"success": True, "message": "Connection successful"}
    except Exception as e:
        error_msg = str(e)
        if "401" in error_msg or "Unauthorized" in error_msg or "Authentication" in error_msg:
            detail = "Authentication failed: Invalid API key"
        elif "404" in error_msg or "Not Found" in error_msg:
            detail = f"Invalid endpoint: {base_url}"
        elif "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
            detail = "Connection timed out"
        else:
            detail = error_msg
        return {"success": False, "message": detail}


if __name__ == "__main__":

    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8001, log_level="info")

