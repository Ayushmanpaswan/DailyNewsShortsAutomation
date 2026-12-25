import asyncio
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from explainer.integrated import fit_narration
from explainer.phase1 import PROFILES, prepare_tts_text, render_voiceover, make_script
from explainer.phase2 import W, H, render_video
from explainer.short_script import make_20s_script


SAMPLE = json.loads(
    (Path(__file__).resolve().parents[1] / "explainer" / "demo_news.json").read_text(encoding="utf-8")
)["news"][0]


class AudioNaturalnessTests(unittest.TestCase):
    def test_prepare_tts_text_expands_abbreviations_and_pauses(self):
        cleaned = prepare_tts_text("UP CM ने 295 KM रूट — नई पहल | देखें")
        self.assertIn("295 किलोमीटर", cleaned)
        self.assertIn("सीएम", cleaned)
        self.assertNotIn("|", cleaned)
        self.assertNotIn("—", cleaned)

    def test_short_script_prefers_concise_word_count_near_natural_tempo(self):
        story = dict(
            SAMPLE,
            detail=(
                "मिशन के तीन प्रमुख उद्देश्य हैं। "
                "चाँद की सतह पर सुरक्षित लैंडिंग करना सबसे जरूरी है। "
                "रोवर में लगे वैज्ञानिक उपकरण वहाँ मौजूद खनिजों और रासायनिक तत्वों की विस्तृत जांच करने के लिए खास तौर पर तैयार किए गए हैं।"
            ),
        )
        script = make_20s_script(story)
        self.assertLessEqual(script["estimated_words"], 40)

    def test_profiles_keep_expected_editorial_invariants(self):
        self.assertEqual(PROFILES["hook"]["pitch"], "+0Hz")
        self.assertNotEqual(PROFILES["hook"], PROFILES["explanation"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_voice_mastering_and_near_20s_tempo_bypass(self):
        async def mock_speech(text, profile, voice, path):
            subprocess.run([
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "sine=frequency=260:duration=4.8",
                "-c:a", "libmp3lame", str(path),
            ], check=True)
            return [{"text": "परीक्षण", "start": 0.2, "end": 0.6}]

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            report = asyncio.run(render_voiceover(make_script(SAMPLE, demo=True), out, "test", mock_speech))
            self.assertTrue((out / "narration.mp3").is_file())
            self.assertGreater(report["duration_seconds"], 19.3)
            self.assertLess(report["duration_seconds"], 20.1)

            fitted = fit_narration(report, out)
            self.assertEqual(fitted["tempo_factor"], 1.0)
            self.assertEqual(fitted["duration_seconds"], 20.0)

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_render_video_ducked_ambient_bed_mix(self):
        class FakeRenderer:
            duration = 1.0
            scenes = [(0.0, "hook", "lander")]

            def frame(self, t):
                return Image.new("RGB", (W, H), "#0b1424")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            narration = out / "narration.mp3"
            video = out / "out.mp4"
            subprocess.run([
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "sine=frequency=280:duration=1",
                "-ar", "48000", "-c:a", "libmp3lame", str(narration),
            ], check=True)
            render_video(FakeRenderer(), narration, video)
            self.assertTrue(video.is_file())
            self.assertGreater(video.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
