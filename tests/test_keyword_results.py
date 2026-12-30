import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

from config import Settings
from pages.research import _filtered_results
from services.cache import JsonCache
from services.export import results_frame, to_excel_csv
from services.google_ads import GoogleAdsKeywordProvider
from services.keyword import KeywordResearchService, normalize_keywords


def record(keyword, volume=10, **extra):
    return {"keyword": keyword, "average_monthly_searches": volume,
            "competition": "不明", "competition_index": None,
            "monthly_volumes": [], "source": "test", **extra}


class KeywordResultsTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.cache = JsonCache(Path(self.directory.name) / "cache.json")
        self.provider = Mock()
        self.service = KeywordResearchService(self.provider, self.cache, Settings(batch_size=2))

    def test_missing_results_zero_variants_and_cache(self):
        self.provider.fetch_metrics.side_effect = [
            [record("cars", 0, close_variants=["car"])], []]
        keywords = ["Car", "cars", "missing"]
        results = self.service.research(keywords)
        self.assertEqual([row["keyword"] for row in results], keywords)
        self.assertEqual([row["average_monthly_searches"] for row in results], [0, 0, None])
        self.assertEqual(results[0]["representative_keyword"], "cars")
        self.assertEqual(results[1]["metric_status"], "類似語と統合")
        self.assertEqual(self.cache.get("metrics", "missing", 30)["metric_status"], "API返却なし")
        self.provider.fetch_metrics.side_effect = None
        self.provider.fetch_metrics.return_value = []
        self.provider.reset_mock()
        self.assertEqual(self.service.research(keywords), results)
        self.provider.fetch_metrics.assert_called_once_with(["missing"])

    def test_exact_match_wins_and_input_spelling_is_preserved(self):
        self.provider.fetch_metrics.return_value = [record("other", 99, close_variants=["word"]), record("word", 5)]
        self.assertEqual(self.service.research(["WORD"])[0]["average_monthly_searches"], 5)
        self.assertEqual(self.service.research(["Word"])[0]["keyword"], "Word")

    def test_legacy_cache_refetched_and_force_refresh(self):
        self.cache.set("metrics", "word", record("word", 0))
        self.provider.fetch_metrics.return_value = [record("word", None)]
        self.assertIsNone(self.service.research(["word"])[0]["average_monthly_searches"])
        self.provider.fetch_metrics.return_value = [record("word", 50)]
        self.assertEqual(self.service.research(["word"], True)[0]["average_monthly_searches"], 50)

    def test_api_failure_is_not_reported_as_unknown(self):
        self.provider.fetch_metrics.side_effect = RuntimeError("API failed")
        with self.assertRaisesRegex(RuntimeError, "API failed"):
            self.service.research(["word"])

    def test_optional_protobuf_fields_distinguish_zero_and_absence(self):
        from google.ads.googleads.client import GoogleAdsClient
        client = GoogleAdsClient(credentials=Mock(), developer_token="test", use_proto_plus=True)
        metrics = client.get_type("KeywordPlanHistoricalMetrics")
        self.assertIsNone(GoogleAdsKeywordProvider._optional_number(metrics, "avg_monthly_searches"))
        metrics.avg_monthly_searches = 0
        self.assertEqual(GoogleAdsKeywordProvider._optional_number(metrics, "avg_monthly_searches"), 0)
        self.assertEqual(GoogleAdsKeywordProvider._micros_to_yen(0), 0)

    def test_unknown_filter_and_literal_text(self):
        rows = [record("a[", None), record("zero", 0), record("known", 10)]
        with patch("pages.research.st") as ui:
            ui.text_input.return_value = ""
            ui.multiselect.return_value = ["不明"]
            ui.checkbox.return_value = True
            ui.slider.return_value = (0, 10)
            self.assertEqual(len(_filtered_results(rows)), 3)
            ui.checkbox.return_value = False
            self.assertEqual(len(_filtered_results(rows)), 2)
            ui.checkbox.return_value = True
            ui.text_input.return_value = "["
            self.assertEqual(len(_filtered_results(rows)), 1)
            ui.text_input.return_value = ""
            ui.slider.return_value = (0, 1)
            self.assertEqual(len(_filtered_results(rows[:1])), 1)

    def test_csv_keeps_unknown_and_zero(self):
        frame = results_frame([record("unknown", None), record("zero", 0)])
        csv = to_excel_csv(frame).decode("utf-8-sig")
        self.assertIn("unknown,不明", csv)
        self.assertIn("zero,0", csv)
        self.assertTrue(pd.isna(frame.iloc[0]["月間平均検索ボリューム"]))

    def test_normalization_reports_unique_targets(self):
        self.assertEqual(normalize_keywords(" Word \nword\n\n two   words "), ["Word", "two words"])
