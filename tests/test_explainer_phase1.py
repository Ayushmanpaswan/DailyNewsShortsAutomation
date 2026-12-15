import asyncio
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from explainer.phase1 import captions_srt, make_script, natural_demo, render_voiceover


SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "explainer" / "demo_news.json").read_text(encoding="utf-8"))["news"][0]


class ExplainerPhase1Test(unittest.TestCase):
    def test_source_grounded_four_part_script(self):
        script = make_script(SAMPLE, demo=True)
        self.assertEqual([x["role"] for x in script["sections"]], ["hook", "reveal", "explanation", "ending"])
        self.assertTrue(script["sections"][0]["text"].endswith("?"))
        self.assertIn("चंद्रयान-3", script["sections"][0]["text"])
        self.assertIn(SAMPLE["detail"], script["sections"][2]["text"])
        self.assertEqual(script["story"]["source_url"], SAMPLE["source_url"])
        self.assertFalse(script["publish_allowed"])
        self.assertEqual(script["mode"], "historical_demo")
        self.assertGreater(script["estimated_words"], 65)
        self.assertNotEqual(script["sections"][0]["voice_profile"], script["sections"][2]["voice_profile"])

    def test_natural_demo_is_explicitly_editorial_and_nonpublishing(self):
        script = natural_demo()
        self.assertFalse(script["publish_allowed"])
        self.assertEqual(script["mode"], "editorial_natural_voice_demo")
        self.assertIn("चंद्रयान तीन", script["sections"][0]["text"])
        self.assertEqual(script["sections"][0]["voice_profile"]["pitch"], "+0Hz")
        self.assertEqual(script["story"]["source_url"], SAMPLE["source_url"])

    def test_missing_facts_are_rejected_not_invented(self):
        with self.assertRaises(ValueError):
            make_script(dict(SAMPLE, detail=SAMPLE["headline"]))
        with self.assertRaises(ValueError):
            make_script(dict(SAMPLE, detail="जानकारी सीमित है।"))

    def test_distressing_news_uses_neutral_hook_and_tone(self):
        detail = "हादसे के बारे में जानकारी जारी की गई है। " + " ".join(["जानकारी"] * 30) + "।"
        script = make_script(dict(SAMPLE, headline="हादसे से जुड़ी जानकारी", detail=detail))
        self.assertEqual(script["sections"][0]["voice_profile"], script["sections"][1]["voice_profile"])
        self.assertIn("क्या हुआ", script["sections"][0]["text"])

    def test_caption_cues_split_at_scene_boundaries(self):
        srt = captions_srt([
            {"text":"पहला","role":"hook","start":0.1,"end":0.5},
            {"text":"सवाल","role":"hook","start":0.5,"end":0.9},
            {"text":"जानकारी","role":"reveal","start":1.2,"end":1.8},
        ])
        self.assertIn("00:00:00,100 --> 00:00:00,900", srt)
        self.assertIn("00:00:01,200 --> 00:00:01,800", srt)
    
    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_audio_assembly_and_timing_with_mock_voice(self):
        # Generates quiet test tones, never claims they are a narrator.
        async def mock_speech(text, profile, voice, path):
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                            "-f", "lavfi", "-i", "sine=frequency=330:duration=1",
                            "-c:a", "libmp3lame", str(path)], check=True)
            return [{"text": "परीक्षण", "start": .1, "end": .5}]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            result = asyncio.run(render_voiceover(make_script(SAMPLE, demo=True), out, "test", mock_speech))
            self.assertTrue((out / "narration.mp3").is_file())
            self.assertTrue((out / "captions.srt").is_file())
            self.assertEqual(len(result["sections"]), 4)
            self.assertEqual(len(result["words"]), 4)
            self.assertGreater(result["words"][1]["start"], result["words"][0]["end"])
            self.assertFalse(result["within_target"])


if __name__ == "__main__":
    unittest.main()
