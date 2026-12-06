import unittest
from unittest.mock import Mock, patch

from services import knowledge_retriever as kb


class ReportRagTests(unittest.TestCase):
    def test_local_floorball_retrieval_cites_sources(self):
        with patch.dict("os.environ", {"ALIYUN_API_KEY": ""}), patch.object(
            kb.settings, "RAG_ENABLED", True, create=True
        ):
            context = kb.retrieve_tactics("Referee", "裁判对角站位与盲区", top_k=3)
        self.assertIn("资料1", context)
        self.assertIn("08_裁判跑位与盲区.md", context)
        self.assertNotIn("README.md", context)

    def test_rrf_combines_rankings(self):
        self.assertEqual(kb._fuse_rankings([[0, 1], [2, 1]]), [1, 0, 2])

    def test_unavailable_cloud_services_keep_local_results(self):
        retriever = Mock()
        retriever.chunks = kb._get_chunks()
        retriever.client.chat.completions.create.side_effect = TimeoutError
        retriever.rank_vectors.side_effect = TimeoutError
        with patch.object(kb.settings, "RAG_RERANK", True), patch.object(
            kb, "_rerank", side_effect=TimeoutError
        ):
            hits = kb._retrieve_hybrid("Team", "快攻与攻防转换", 4, retriever)
        self.assertEqual(len(hits), 4)
        self.assertTrue(any("快速反击" in hit["file"] for hit in hits))

    def test_cloud_plan_and_rerank_change_order(self):
        retriever = Mock()
        retriever.chunks = kb._get_chunks()
        retriever.client.chat.completions.create.return_value.choices = [
            Mock(message=Mock(content='{"queries": ["快攻反击"]}'))
        ]
        retriever.rank_vectors.return_value = [0, 1]
        with patch.object(kb.settings, "RAG_RERANK", True), patch.object(
            kb, "_rerank", return_value=[1]
        ) as rerank:
            hits = kb._retrieve_hybrid("Team", "攻防转换", 3, retriever)
        retriever.rank_vectors.assert_called_once_with("快攻反击", 20)
        self.assertTrue(rerank.call_args.args[1][1].startswith(hits[0]["text"]))
        self.assertEqual(len(hits), 3)

    def test_disabled_enhancement_uses_existing_path(self):
        with patch.object(kb.settings, "RAG_ENABLED", False, create=True), patch.dict(
            "os.environ", {"ALIYUN_API_KEY": ""}
        ), patch.object(kb, "_retrieve_hybrid", create=True) as hybrid:
            self.assertIn("参考", kb.retrieve_tactics("Team", "防守"))
        hybrid.assert_not_called()


if __name__ == "__main__":
    unittest.main()
