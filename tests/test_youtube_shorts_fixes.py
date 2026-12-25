import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import fetch_news
import youtube_upload
from explainer.integrated import generate_metadata
from explainer.short_script import make_20s_script


SAMPLE = json.loads(
    (Path(__file__).resolve().parents[1] / "explainer" / "demo_news.json").read_text(encoding="utf-8")
)["news"][0]


class YoutubeShortsFixTests(unittest.TestCase):
    def test_youtube_description_appends_hashtags_and_respects_limit(self):
        metadata = {
            "title": "Test #Shorts",
            "description": "मुख्य खबर का विवरण।",
            "hashtags": ["#HindiNews", "#DailyNews", "#Shorts", "#HindiNews"],
            "tags": ["Hindi news"],
            "image_credits": ["Original graphic"],
        }
        result = youtube_upload.format_youtube_description(metadata)
        self.assertIn("#Shorts", result)
        self.assertIn("#HindiNews", result)
        self.assertEqual(result.count("#HindiNews"), 1)

        long_metadata = dict(metadata, description="A" * 4985)
        bounded = youtube_upload.format_youtube_description(long_metadata)
        self.assertLessEqual(len(bounded), youtube_upload.MAX_DESCRIPTION_CHARS)
        self.assertTrue(bounded.endswith("#Shorts"))

    def test_word_boundary_title_preserves_shorts_tag(self):
        long_headline = (
            "मुंबई और नवी मुंबई एयरपोर्ट को जोड़ेगी नई मेट्रो लाइन, "
            "साढ़े आठ किलोमीटर लंबे रूट पर कई आधुनिक स्टेशन तैयार होंगे"
        )
        story = dict(SAMPLE, headline=long_headline, image_attribution="News & Awareness")
        metadata = generate_metadata(Path("."), story)
        self.assertLessEqual(len(metadata["title"]), 100)
        self.assertTrue(metadata["title"].endswith("#Shorts"))
        self.assertNotIn("#Shor ", metadata["title"])

        fetch_meta = fetch_news.build_youtube_metadata([story])
        self.assertLessEqual(len(fetch_meta["title"]), 100)
        self.assertTrue(fetch_meta["title"].endswith("#Shorts"))

        clipped = youtube_upload.fit_youtube_title(f"{long_headline} #Shorts")
        self.assertLessEqual(len(clipped), 100)
        self.assertTrue(clipped.endswith("#Shorts"))

    def test_youtube_upload_sets_hindi_language_and_hashtags(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "daily_news_short.mp4"
            video.write_bytes(b"mp4-fixture")
            meta_file = root / "youtube_metadata.json"
            meta_file.write_text(json.dumps({
                "title": "बड़ी खबर #Shorts",
                "description": "स्रोत पर आधारित जानकारी।",
                "hashtags": ["#HindiNews", "#Shorts"],
                "tags": ["Hindi news"],
                "image_credits": ["News & Awareness"],
            }, ensure_ascii=False), encoding="utf-8")

            youtube_mock = MagicMock()
            youtube_mock.videos.return_value.insert.return_value.execute.return_value = {
                "id": "AbCdEf12345",
                "status": {"privacyStatus": "public"},
            }

            with patch.object(youtube_upload, "VIDEO_FILE", video), \
                 patch.object(youtube_upload, "METADATA_FILE", meta_file), \
                 patch.object(youtube_upload, "get_credentials", return_value=object()), \
                 patch.object(youtube_upload, "MediaFileUpload", return_value=MagicMock()), \
                 patch.object(youtube_upload, "build", return_value=youtube_mock), \
                 patch.object(sys, "argv", ["youtube_upload.py", "--privacy", "public"]):
                youtube_upload.main()

            call_kwargs = youtube_mock.videos.return_value.insert.call_args.kwargs
            snippet = call_kwargs["body"]["snippet"]
            self.assertEqual(snippet["defaultLanguage"], "hi")
            self.assertEqual(snippet["defaultAudioLanguage"], "hi")
            self.assertIn("#Shorts", snippet["description"])
            self.assertIn("#HindiNews", snippet["description"])

    def test_short_script_uses_curiosity_hook_and_keeps_word_budget(self):
        script = make_20s_script(SAMPLE)
        self.assertEqual([s["role"] for s in script["sections"]], ["hook", "reveal", "explanation", "ending"])
        self.assertLessEqual(script["estimated_words"], 48)
        self.assertIn("चंद्रयान-3", script["sections"][0]["text"])
        self.assertNotIn("क्या है नया अपडेट?", script["sections"][0]["text"])
        self.assertIn("इसरो", script["sections"][3]["text"])

    def test_explainer_fetch_prioritizes_mappable_stories_over_unmapped_ones(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / "data"
            data.mkdir()
            now_ts = datetime.now(timezone.utc).timestamp()
            unmapped_transport = dict(
                SAMPLE,
                headline="नई मेट्रो लाइन का सर्वे जल्द शुरू होगा",
                detail=(
                    "मेट्रो लाइन से शहर के लाखों यात्रियों को आवागमन में बड़ी सुविधा मिलने की उम्मीद है। "
                    "इसके लिए प्रारंभिक सर्वे और तकनीकी जांच का काम तेजी से आगे बढ़ाया जा रहा है।"
                ),
                _timestamp=now_ts,
                published="test",
            )
            mapped_story = dict(
                SAMPLE,
                headline="इसरो का नया अंतरिक्ष प्रक्षेपण सफल रहा",
                detail=(
                    "भारतीय अंतरिक्ष अनुसंधान संगठन ने अपने नए मिशन में अहम वैज्ञानिक उपलब्धि हासिल की है। "
                    "इस अभियान के तहत अंतरिक्ष में नए प्रयोग और डेटा संकलन का काम आगे बढ़ाया जाएगा।"
                ),
                _timestamp=now_ts - 60,
                published="test",
            )
            image_fields = {
                key: "fixture"
                for key in (
                    "image_source_url", "image_page_url", "image_author",
                    "image_license", "image_license_url", "image_attribution",
                    "image_relevance_evidence", "image_title",
                )
            }
            image_fields["image_sharealike"] = False
            paths = {
                "BASE_DIR": root, "DATA_DIR": data,
                "OUTPUT_FILE": data / "news_data.json",
                "SEO_FILE": data / "youtube_metadata.json",
                "HISTORY_FILE": data / "news_history.json",
                "OUTPUT_DIR": root / "output",
                "IMAGE_DIR": root / "output/news_images",
                "POSTER_DIR": root / "output/posters",
                "VIDEO_FILE": root / "output/daily_news_short.mp4",
                "REVIEW_FILE": root / "output/review_report.md",
                "LEGACY_POSTER_FILE": root / "output/daily_news_poster.png",
                "REJECTION_LOG_FILE": data / "image_rejection_log.json",
            }
            paths["HISTORY_FILE"].write_text('{"headlines":[]}', encoding="utf-8")

            def fake_queries(item):
                return ["ISRO launch"] if "इसरो" in item["headline"] else []

            def fake_select(item, image_path, used_hashes, rejection):
                if not fake_queries(item):
                    raise ValueError("no mapping")
                return image_fields

            with patch.multiple(fetch_news, **paths), \
                 patch.object(fetch_news, "RSS_FEEDS", [("Fixture", "भारत", "https://example.invalid/feed")]), \
                 patch.object(fetch_news, "fetch_feed", return_value=[unmapped_transport, mapped_story]), \
                 patch.object(fetch_news, "prefetch_queries"), \
                 patch.object(fetch_news, "search_queries", side_effect=fake_queries), \
                 patch.object(fetch_news, "story_mapping", return_value={}), \
                 patch.object(fetch_news, "select_image", side_effect=fake_select):
                fetch_news._run(explainer=True)

            saved = json.loads(paths["OUTPUT_FILE"].read_text(encoding="utf-8"))
            self.assertEqual(saved["news"][0]["headline"], mapped_story["headline"])
            self.assertEqual(saved["news"][0]["visual_type"], "licensed_photo")


if __name__ == "__main__":
    unittest.main()
