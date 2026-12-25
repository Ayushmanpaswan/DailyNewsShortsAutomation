import asyncio
import json
import subprocess
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from explainer.phase1 import (
    _split_continuous_timings,
    alignment_to_words,
    make_script,
    prepare_tts_text,
    render_voiceover,
)
from licensed_images import _relevance, search_queries, story_mapping


SAMPLE = json.loads(
    (Path(__file__).resolve().parents[1] / "explainer" / "demo_news.json").read_text(encoding="utf-8")
)["news"][0]


class PhotoRelevanceAndTtsTests(unittest.TestCase):
    def test_samay_raina_does_not_match_rain(self):
        item = {
            "headline": "Samay Raina ने काजी तौकीर के साथ पी कश्मीरी नून चाय",
            "detail": "कश्मीर में कलाकारों की मुलाकात की चर्चा हो रही है।",
        }
        mapping = story_mapping(item)
        self.assertNotIn("rain", mapping["context_terms"])

    def test_broad_india_weather_story_does_not_accept_unrelated_botanical_photo(self):
        item = {
            "headline": "क्रिसमस पर दिल्ली में ऋषिकेश जैसी ठंड, UP-बिहार में घने कोहरे का अलर्ट; कई राज्यों में बारिश के आसार",
            "detail": "उत्तर भारत में कड़ाके की ठंड का दौर जारी है और बारिश की संभावना जताई गई है।",
        }
        self.assertEqual(story_mapping(item)["status"], "rejected")
        self.assertEqual(search_queries(item), [])

        ergaj_page = {"title": "File:Ergaj (Urdu- ايڙگج) (14334181377).jpg", "categories": [{"title": "Category:Flora of India"}]}
        ergaj_meta = {
            "ObjectName": {"value": "Ergaj"},
            "ImageDescription": {"value": "Rain tree pod photographed in Thane, India"},
            "Artist": {"value": "Dinesh Valke from Thane, India"},
        }
        self.assertIsNone(_relevance(item, ergaj_page, ergaj_meta))

    def test_biology_photo_rejected_for_non_biology_specific_story(self):
        item = {
            "headline": "इसरो के नए मिशन के प्रक्षेपण की तैयारी",
            "detail": "इसरो ने प्रक्षेपण की तिथि घोषित कर दी है।",
        }
        page = {"title": "File:ISRO plant.jpg", "categories": [{"title": "Category:Flora of India"}]}
        meta = {"ImageDescription": {"value": "Indian Space Research Organisation launch garden flora"}}
        self.assertIsNone(_relevance(item, page, meta))

    def test_prepare_tts_text_handles_indian_states_and_acronyms(self):
        text = prepare_tts_text("UP-बिहार में ठंड, IMD और ISRO का अलर्ट; MP-CG में 50 KM असर")
        self.assertIn("यूपी बिहार", text)
        self.assertIn("आईएमडी", text)
        self.assertIn("इसरो", text)
        self.assertIn("एमपी", text)
        self.assertIn("50 किलोमीटर", text)

    def test_elevenlabs_alignment_converts_to_words(self):
        alignment = {
            "characters": list("नमस्ते भारत"),
            "character_start_times_seconds": [0.0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.35, 0.4, 0.45, 0.5, 0.55],
            "character_end_times_seconds": [0.05, 0.1, 0.15, 0.2, 0.25, 0.35, 0.4, 0.45, 0.5, 0.55, 0.65],
        }
        words = alignment_to_words(alignment)
        self.assertEqual([w["text"] for w in words], ["नमस्ते", "भारत"])
        self.assertAlmostEqual(words[0]["start"], 0.0)
        self.assertAlmostEqual(words[1]["end"], 0.65)

    def test_continuous_timings_split_across_four_sections(self):
        section_texts = ["पहला सवाल क्या है", "मुख्य खबर यह है", "पूरी बात विस्तार से पढ़ें", "आपकी राय क्या है"]
        words = [{"text": f"w{i}", "start": i * 0.5, "end": i * 0.5 + 0.4} for i in range(16)]
        spans = _split_continuous_timings(section_texts, words, 8.0)
        self.assertEqual(len(spans), 4)
        self.assertEqual(spans[0][0], 0.0)
        self.assertEqual(spans[-1][1], 8.0)

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_trailing_silence_is_trimmed_in_render_voiceover(self):
        async def speech_with_silence(text, profile, voice, path):
            subprocess.run([
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "sine=frequency=330:duration=0.6",
                "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono:d=1.2",
                "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1",
                "-c:a", "libmp3lame", str(path),
            ], check=True)
            return [{"text": "जांच", "start": 0.1, "end": 0.5}]

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            report = asyncio.run(render_voiceover(make_script(SAMPLE, demo=True), out, "test", speech_with_silence))
            # 4 sections * ~0.64s (after stripping 1.2s trailing silence) + ~0.47s gaps << 7.2s raw
            self.assertLess(report["duration_seconds"], 4.0)


if __name__ == "__main__":
    unittest.main()
