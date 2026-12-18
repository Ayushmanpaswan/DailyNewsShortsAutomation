import json
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from explainer.short_script import make_20s_script, TARGET_SECONDS
from explainer.integrated import check_publish_story
from unittest.mock import patch, Mock
import facebook_upload

SAMPLE=json.loads((Path(__file__).resolve().parents[1]/"explainer/demo_news.json").read_text(encoding="utf-8"))["news"][0]
class Short20Tests(unittest.TestCase):
    def test_compact_script(self):
        script=make_20s_script(SAMPLE)
        self.assertEqual(script["target_seconds"],[20,20])
        self.assertLessEqual(script["estimated_words"],48)
        self.assertEqual(len(script["sections"]),4)
        self.assertEqual(TARGET_SECONDS,20)

    def test_only_fresh_approved_publisher(self):
        valid=dict(SAMPLE,publisher="NDTV Hindi",source_url="https://ndtv.in/india/example",
                   published=format_datetime(datetime.now(timezone.utc)-timedelta(hours=1)))
        check_publish_story(valid)
        with self.assertRaises(ValueError):
            check_publish_story(dict(valid,source_url="https://wrong.example/"))
        with self.assertRaises(ValueError):
            check_publish_story(dict(valid,published="Mon, 1 Jan 2024 00:00:00 GMT"))

    @patch("facebook_upload.requests.get")
    def test_page_verification_fails_closed(self, get):
        get.return_value=Mock(ok=True)
        get.return_value.json.return_value={"id":"123","username":"different"}
        with self.assertRaises(RuntimeError):
            facebook_upload.verify_page("123","not-a-real-token","newsandawarenesstez")
        get.return_value.json.return_value={"id":"123","username":"newsandawarenesstez"}
        facebook_upload.verify_page("123","not-a-real-token","newsandawarenesstez")

if __name__=="__main__": unittest.main()
