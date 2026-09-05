"""比赛技术统计导入的无数据库单元测试。"""

import os
import sys
import tempfile
import unittest
import json

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.match_stats import normalize_match_draft, parse_csv_bytes, validate_match_draft
from models.match_stats import Match, MatchPlayerStat, MatchTeamStat
from models.player import Player
from models.task import Task
from models.association import Association
from models.player_results import PlayerResults
from models.base import Base
import services.match_stats_repository as match_stats_repository
from services.match_stats_repository import (
    append_official_stats_to_reports,
    create_match_from_draft,
    get_match_center_detail,
    get_player_center_list,
    update_player_profile,
)
from services.match_stats_vision import parse_vision_draft_json


class PlayerArtifactManifestTests(unittest.TestCase):
    def test_manifest_uses_match_period_task_and_real_player_directory(self):
        """视频图表不能写进数据库，应按赛事、节次、任务和真实球员落盘。"""
        from services.player_artifacts import write_player_artifact_manifest

        with tempfile.TemporaryDirectory() as directory:
            source_dir = os.path.join(directory, "source")
            os.makedirs(source_dir)
            source_paths = {}
            for name in ("heatmap", "trajectory", "radar"):
                path = os.path.join(source_dir, f"{name}.png")
                with open(path, "wb") as file:
                    file.write(name.encode("utf-8"))
                source_paths[name] = path
            manifest_path = write_player_artifact_manifest(
                results_root=directory,
                match_id=12,
                period=2,
                task_id="task-q2",
                player_id=45,
                artifacts=source_paths,
            )

            self.assertTrue(
                manifest_path.replace("\\", "/").endswith(
                    "match_12/period_2/task_task-q2/player_45/manifest.json"
                )
            )
            with open(manifest_path, encoding="utf-8") as file:
                manifest = json.load(file)
            self.assertEqual(12, manifest["matchId"])
            self.assertEqual(2, manifest["period"])
            self.assertEqual("task-q2", manifest["taskId"])
            self.assertEqual(45, manifest["playerId"])
            self.assertEqual("heatmap.png", manifest["artifacts"]["heatmap"])
            self.assertEqual("trajectory.png", manifest["artifacts"]["trajectory"])
            self.assertEqual("radar.png", manifest["artifacts"]["radar"])
            self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(manifest_path), "heatmap.png")))


class MatchingCandidateTests(unittest.TestCase):
    def test_candidate_list_keeps_one_representative_per_track_and_limits_to_match_roster_size(self):
        """人工配对只应显示有限的 Track 图片，不能把全部碎片轨迹塞进页面。"""
        from services.matching_candidates import select_matching_candidates

        rows = [
            {"trackId": 7, "frameId": 10, "targetImagePath": "seven.jpg", "predict_role": "Red Player"},
            {"trackId": 8, "frameId": 11, "targetImagePath": "eight.jpg", "predict_role": "Blue Player"},
            {"trackId": 9, "frameId": 12, "targetImagePath": "nine.jpg", "predict_role": "Red Player"},
        ]
        candidates = select_matching_candidates(rows, {7: 600, 8: 50, 9: 200}, max_candidates=2)

        self.assertEqual([7, 9], [row["trackId"] for row in candidates])
        self.assertEqual("seven.jpg", candidates[0]["trackImage"])
        self.assertEqual("Red Player", candidates[0]["role"])


class MatchStatsValidationTests(unittest.TestCase):
    def test_report_append_marks_imported_statistics_as_a_separate_source(self):
        """若报告混淆视频测量与导入技术统计，教练会误把相关性当作视频识别结论。"""
        with tempfile.TemporaryDirectory() as directory:
            player_path = os.path.join(directory, "Player.md")
            team_path = os.path.join(directory, "Team.md")
            for path in (player_path, team_path):
                with open(path, "w", encoding="utf-8") as file:
                    file.write("# 原有视频报告\n")
            append_official_stats_to_reports(
                directory,
                ["## 比赛技术统计（导入数据）\n球员：甲；得分：2。"],
                "红队 2 : 0 蓝队",
            )
            with open(player_path, encoding="utf-8") as file:
                self.assertIn("比赛技术统计（导入数据）", file.read())
            with open(team_path, encoding="utf-8") as file:
                self.assertIn("红队 2 : 0 蓝队", file.read())

    def test_vision_json_parser_accepts_markdown_wrapped_object(self):
        """视觉模型经常用 Markdown 代码块包裹 JSON，若不剥离会导致图片导入无效。"""
        parsed = parse_vision_draft_json(
            "```json\n{\"match\": {\"teamAName\": \"红队\"}, \"playerStats\": []}\n```"
        )
        self.assertEqual("红队", parsed["match"]["teamAName"])

    def test_csv_parser_recovers_match_metadata_and_shooting_pairs(self):
        """标准 CSV 若丢失比赛元信息或 4/12 投篮字段，导入预览就无法校验。"""
        draft = parse_csv_bytes(
            "match_date,venue,team_name,team_score,jersey_number,player_name,points,two_pt,three_pt,free_throw\n"
            "2026-08-13,球馆,红队,2,7,甲,2,1/1,0/0,0/0\n"
            "2026-08-13,球馆,蓝队,0,8,乙,0,0/0,0/0,0/0\n".encode("utf-8")
        )
        normalized = normalize_match_draft(draft)

        self.assertEqual("红队", normalized["match"]["teamAName"])
        self.assertEqual("蓝队", normalized["match"]["teamBName"])
        self.assertEqual(1, normalized["playerStats"][0]["twoPtMade"])
        self.assertEqual(1, normalized["playerStats"][0]["twoPtAttempted"])

    def test_confirmed_draft_creates_one_match_two_team_rows_and_player_rows(self):
        """确认导入若未拆成比赛/球队/球员三层，后续无法按 taskId 和 trackId 查找。"""
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        draft = normalize_match_draft({
            "match": {"teamAName": "红队", "teamBName": "蓝队", "teamAScore": 2, "teamBScore": 0},
            "playerStats": [
                {"teamName": "红队", "jerseyNumber": "7", "playerName": "甲", "points": 2,
                 "twoPt": "1/1", "threePt": "0/0", "freeThrow": "0/0"},
                {"teamName": "蓝队", "jerseyNumber": "8", "playerName": "乙", "points": 0,
                 "twoPt": "0/0", "threePt": "0/0", "freeThrow": "0/0"},
            ],
        })

        match = create_match_from_draft(session, draft)

        self.assertIsNotNone(match.matchId)
        self.assertEqual(1, session.query(Match).count())
        self.assertEqual(2, session.query(MatchTeamStat).count())
        self.assertEqual(2, session.query(MatchPlayerStat).count())
        self.assertEqual("甲", session.query(MatchPlayerStat).filter_by(teamName="红队").one().playerName)
        session.close()

    def test_confirmed_draft_creates_reusable_player_profiles_by_name_and_team(self):
        """同名同队的两场统计若未复用球员档案，球员管理会把同一人拆成多行。"""
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        first = normalize_match_draft({
            "match": {"teamAName": "红队", "teamBName": "蓝队", "teamAScore": 2, "teamBScore": 0},
            "playerStats": [
                {"teamName": "红队", "playerName": "甲", "points": 2, "twoPt": "1/1", "threePt": "0/0", "freeThrow": "0/0"},
                {"teamName": "蓝队", "playerName": "乙", "points": 0, "twoPt": "0/0", "threePt": "0/0", "freeThrow": "0/0"},
            ],
        })
        second = normalize_match_draft({
            "match": {"teamAName": "红队", "teamBName": "绿队", "teamAScore": 4, "teamBScore": 0},
            "playerStats": [
                {"teamName": "红队", "playerName": "甲", "points": 4, "twoPt": "2/2", "threePt": "0/0", "freeThrow": "0/0"},
                {"teamName": "绿队", "playerName": "丙", "points": 0, "twoPt": "0/0", "threePt": "0/0", "freeThrow": "0/0"},
            ],
        })

        create_match_from_draft(session, first)
        create_match_from_draft(session, second)

        profile = session.query(Player).filter_by(playerName="甲", teamName="红队").one()
        rows = session.query(MatchPlayerStat).filter_by(playerId=profile.playerId).all()
        self.assertEqual(1, session.query(Player).filter_by(playerName="甲", teamName="红队").count())
        self.assertEqual(2, len(rows))
        session.close()

    def test_match_center_and_player_center_read_the_same_official_stat_rows(self):
        """赛事页与球员页若各自拼不同数据，会出现比分存在而球员赛程为空的断链。"""
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        draft = normalize_match_draft({
            "match": {"matchDate": "2026-08-13", "teamAName": "红队", "teamBName": "蓝队", "teamAScore": 2, "teamBScore": 0},
            "playerStats": [
                {"teamName": "红队", "playerName": "甲", "points": 2, "twoPt": "1/1", "threePt": "0/0", "freeThrow": "0/0"},
                {"teamName": "蓝队", "playerName": "乙", "points": 0, "twoPt": "0/0", "threePt": "0/0", "freeThrow": "0/0"},
            ],
        })
        match = create_match_from_draft(session, draft)

        detail = get_match_center_detail(session, match.matchId)
        players = get_player_center_list(session)

        self.assertEqual("红队", detail["match"]["teamAName"])
        self.assertEqual(2, len(detail["players"]))
        self.assertEqual("none", detail["players"][0]["videoStatus"])
        self.assertEqual(1, next(row for row in players if row["playerName"] == "甲")["matchCount"])
        session.close()

    def test_updating_player_profile_keeps_original_match_stat_values(self):
        """修正档案姓名或球队时不应覆盖历史比赛中已确认的得分等原始统计。"""
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        draft = normalize_match_draft({
            "match": {"teamAName": "红队", "teamBName": "蓝队", "teamAScore": 2, "teamBScore": 0},
            "playerStats": [
                {"teamName": "红队", "playerName": "甲", "points": 2, "twoPt": "1/1", "threePt": "0/0", "freeThrow": "0/0"},
                {"teamName": "蓝队", "playerName": "乙", "points": 0, "twoPt": "0/0", "threePt": "0/0", "freeThrow": "0/0"},
            ],
        })
        create_match_from_draft(session, draft)
        profile = session.query(Player).filter_by(playerName="甲", teamName="红队").one()
        original_stat = session.query(MatchPlayerStat).filter_by(playerId=profile.playerId).one()
        original_stat.nameNeedsReview = 1
        session.commit()

        update_player_profile(session, profile.playerId, "甲（已核对）", "红队", confirmed=True)

        self.assertEqual("甲（已核对）", session.query(Player).filter_by(playerId=profile.playerId).one().playerName)
        self.assertEqual(2, session.query(MatchPlayerStat).filter_by(playerId=profile.playerId).one().points)
        self.assertEqual(0, session.query(MatchPlayerStat).filter_by(playerId=profile.playerId).one().nameNeedsReview)
        session.close()

    def test_deleting_one_match_keeps_profiles_used_by_another_match(self):
        """若删除赛事误删跨比赛球员档案，球员历史列表会在删错一场比赛后断裂。"""
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        first = normalize_match_draft({
            "match": {"teamAName": "红队", "teamBName": "蓝队", "teamAScore": 2, "teamBScore": 0},
            "playerStats": [
                {"teamName": "红队", "playerName": "甲", "points": 2, "twoPt": "1/1", "threePt": "0/0", "freeThrow": "0/0"},
                {"teamName": "蓝队", "playerName": "乙", "points": 0, "twoPt": "0/0", "threePt": "0/0", "freeThrow": "0/0"},
            ],
        })
        second = normalize_match_draft({
            "match": {"teamAName": "红队", "teamBName": "绿队", "teamAScore": 4, "teamBScore": 0},
            "playerStats": [
                {"teamName": "红队", "playerName": "甲", "points": 4, "twoPt": "2/2", "threePt": "0/0", "freeThrow": "0/0"},
                {"teamName": "绿队", "playerName": "丙", "points": 0, "twoPt": "0/0", "threePt": "0/0", "freeThrow": "0/0"},
            ],
        })
        first_match = create_match_from_draft(session, first)
        create_match_from_draft(session, second)

        self.assertTrue(
            hasattr(match_stats_repository, "delete_match_center"),
            "赛事管理需要提供安全删除单场比赛的服务",
        )
        result = match_stats_repository.delete_match_center(session, first_match.matchId)

        self.assertTrue(result["deleted"])
        self.assertEqual(1, session.query(Match).count())
        self.assertEqual(2, session.query(MatchPlayerStat).count())
        self.assertEqual(1, session.query(Player).filter_by(playerName="甲", teamName="红队").count())
        self.assertEqual(0, session.query(Player).filter_by(playerName="乙", teamName="蓝队").count())
        session.close()

    def test_report_context_uses_only_the_official_stats_linked_to_this_video_task(self):
        """若报告上下文混入未关联球员的官方数据，会把别人的得分和篮板归因到错误轨迹。"""
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        draft = normalize_match_draft({
            "match": {"teamAName": "红队", "teamBName": "蓝队", "teamAScore": 2, "teamBScore": 0},
            "playerStats": [
                {"teamName": "红队", "playerName": "甲", "points": 2, "rebounds": 5, "twoPt": "1/1", "threePt": "0/0", "freeThrow": "0/0"},
                {"teamName": "蓝队", "playerName": "乙", "points": 0, "rebounds": 9, "twoPt": "0/0", "threePt": "0/0", "freeThrow": "0/0"},
            ],
        })
        match = create_match_from_draft(session, draft)
        task = Task(taskId="task-report", videoPath="video.mp4", status="completed", progress=100, matchId=match.matchId)
        session.add(task)
        stat_a = session.query(MatchPlayerStat).filter_by(matchId=match.matchId, playerName="甲").one()
        session.add(Association(taskId=task.taskId, trackId=7, playerId=stat_a.playerId, matchPlayerStatId=stat_a.id))
        session.commit()

        self.assertTrue(
            hasattr(match_stats_repository, "build_task_official_stats_context"),
            "报告生成前需要构建本任务已关联的官方技术统计上下文",
        )
        context = match_stats_repository.build_task_official_stats_context(session, task.taskId)

        self.assertIn("球员：甲；球队：红队；得分：2；篮板：5", context)
        self.assertNotIn("球员：乙", context)
        self.assertIn("本场比分：红队 2 : 0 蓝队", context)
        session.close()

    def test_player_match_detail_keeps_video_results_separated_by_period_and_sums_completed_periods(self):
        """单节热图不能被当成整场图；只有已完成并人工关联的节次可进入视频累计值。"""
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        draft = normalize_match_draft({
            "match": {"teamAName": "红队", "teamBName": "蓝队", "teamAScore": 2, "teamBScore": 0},
            "playerStats": [
                {"teamName": "红队", "playerName": "甲", "points": 2, "twoPt": "1/1", "threePt": "0/0", "freeThrow": "0/0"},
                {"teamName": "蓝队", "playerName": "乙", "points": 0, "twoPt": "0/0", "threePt": "0/0", "freeThrow": "0/0"},
            ],
        })
        match = create_match_from_draft(session, draft)
        stat = session.query(MatchPlayerStat).filter_by(matchId=match.matchId, playerName="甲").one()
        session.add_all([
            Task(taskId="q1", videoPath="q1.mp4", status="completed", progress=100, matchId=match.matchId, period=1),
            Task(taskId="q2", videoPath="q2.mp4", status="completed", progress=100, matchId=match.matchId, period=2),
        ])
        session.flush()
        session.add_all([
            Association(taskId="q1", trackId=7, playerId=stat.playerId, matchPlayerStatId=stat.id),
            Association(taskId="q2", trackId=9, playerId=stat.playerId, matchPlayerStatId=stat.id),
            PlayerResults(taskId="q1", playerId=stat.playerId, totalMovement=120.0, changeDirectionTimes=3, highIntensityRunningTime=8.0),
            PlayerResults(taskId="q2", playerId=stat.playerId, totalMovement=80.0, changeDirectionTimes=2, highIntensityRunningTime=4.0),
        ])
        session.commit()

        detail = match_stats_repository.get_player_match_center_detail(session, stat.playerId, match.matchId)

        self.assertEqual([1, 2], [item["period"] for item in detail["game"]["videoPeriods"]])
        self.assertEqual(200.0, detail["game"]["videoSummary"]["totalMovement"])
        self.assertEqual(5, detail["game"]["videoSummary"]["changeDirectionTimes"])
        self.assertEqual(12.0, detail["game"]["videoSummary"]["highIntensityRunningTime"])
        session.close()

    def test_models_keep_one_match_per_game_and_one_stat_row_per_player(self):
        """错误的表结构会迫使每场比赛建表，无法将轨迹稳定关联到单场球员。"""
        self.assertEqual("matches", Match.__tablename__)
        self.assertEqual("match_team_stats", MatchTeamStat.__tablename__)
        self.assertEqual("match_player_stats", MatchPlayerStat.__tablename__)
        self.assertIn("matchId", MatchPlayerStat.__table__.columns)
        self.assertIn("teamName", MatchPlayerStat.__table__.columns)
        self.assertIn("points", MatchPlayerStat.__table__.columns)

    def test_normalize_and_validate_standard_two_team_draft(self):
        """遗漏的分隔字段或中文字段映射会导致导入草稿无法确认。"""
        draft = normalize_match_draft({
            "match": {
                "matchDate": "2026-08-13",
                "venue": "上海体育场汇空间B1层",
                "teamAName": "Jubilee Phoenix",
                "teamBName": "Suzhou Elite",
                "teamAScore": "8",
                "teamBScore": "23",
            },
            "playerStats": [
                {
                    "teamName": "Jubilee Phoenix", "jerseyNumber": "24", "playerName": "Vincent",
                    "points": "8", "rebounds": "8", "assists": "3", "steals": "4", "blocks": "9",
                    "twoPt": "4/12", "threePt": "0/0", "freeThrow": "0/0",
                    "defensiveRebounds": "2", "offensiveRebounds": "6", "turnovers": "3",
                },
                {
                    "teamName": "Suzhou Elite", "jerseyNumber": "23", "playerName": "丁鹰宇",
                    "points": "23", "rebounds": "10", "assists": "2", "steals": "5", "blocks": "1",
                    "twoPt": "10/14", "threePt": "0/1", "freeThrow": "3/4",
                    "defensiveRebounds": "5", "offensiveRebounds": "5", "turnovers": "4",
                },
            ],
        })

        validation = validate_match_draft(draft)

        self.assertEqual([], validation["errors"])
        self.assertEqual(4, draft["playerStats"][0]["twoPtMade"])
        self.assertEqual(12, draft["playerStats"][0]["twoPtAttempted"])
        self.assertEqual(23, draft["match"]["teamBScore"])

    def test_validation_blocks_impossible_shooting_and_score_mismatch(self):
        """命中大于出手或球员得分和球队比分不一致时不能写库。"""
        draft = normalize_match_draft({
            "match": {"teamAName": "红队", "teamBName": "蓝队", "teamAScore": 2, "teamBScore": 0},
            "playerStats": [
                {
                    "teamName": "红队", "jerseyNumber": "7", "playerName": "甲",
                    "points": 2, "twoPtMade": 3, "twoPtAttempted": 2,
                    "threePtMade": 0, "threePtAttempted": 0,
                    "freeThrowMade": 0, "freeThrowAttempted": 0,
                },
                {
                    "teamName": "蓝队", "jerseyNumber": "8", "playerName": "乙",
                    "points": 0, "twoPtMade": 0, "twoPtAttempted": 0,
                    "threePtMade": 0, "threePtAttempted": 0,
                    "freeThrowMade": 0, "freeThrowAttempted": 0,
                },
            ],
        })

        validation = validate_match_draft(draft)

        self.assertTrue(any("命中数不能大于出手数" in error for error in validation["errors"]))
        self.assertTrue(any("得分" in error for error in validation["errors"]))


if __name__ == "__main__":
    unittest.main()
