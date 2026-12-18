import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
import fetch_news
from explainer.integrated import validate_story, generate_metadata, fit_narration
from explainer.phase2 import scenes_for, caption_groups
from explainer.cinematic import CinematicRenderer

SAMPLE = json.loads((Path(__file__).resolve().parents[1]/"explainer"/"demo_news.json").read_text(encoding="utf-8"))["news"][0]

class IntegrationTests(unittest.TestCase):
    def test_validate_one_story_and_generic_render(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            photo=root/"output"/"news_images"/"news_01.jpg"
            photo.parent.mkdir(parents=True)
            Image.new("RGB",(1200,800),"#9c897e").save(photo)
            story=dict(SAMPLE,image=str(photo.relative_to(root)),image_author="A long test credit "*6,
                       image_attribution="A long photograph credit with URL "+("https://example.invalid/"+"x"*200),
                       image_page_url="https://example.invalid/file",image_source_url="https://example.invalid/image",
                       image_license="CC BY 4.0",image_relevance_evidence="Fixture only")
            result,path,script=validate_story({"news":[story]},root)
            self.assertEqual(path,photo)
            self.assertEqual(result,story)
            self.assertFalse(script["publish_allowed"])
            self.assertEqual(len(generate_metadata(root,story)["image_credits"]),1)
            for bad in ({"news":[]},{"news":[story,story]},{"news":[dict(story,image="../not-selected.jpg")]},
                        {"news":[dict(story,image_license="")]},{"news":[dict(story,detail=story["headline"])]}):
                with self.assertRaises(ValueError):validate_story(bad,root)
            roles=["hook","reveal","explanation","ending"]
            timing={"duration_seconds":32,"sections":[{"role":r,"start":i*8,"end":(i+1)*8} for i,r in enumerate(roles)],
                    "words":[{"role":r,"text":"परीक्षण","start":i*8+.1,"end":i*8+.5} for i,r in enumerate(roles)]}
            scenes=scenes_for(script,timing,False)
            renderer=CinematicRenderer(script,timing,{"lander":photo},False,scenes,caption_groups(timing["words"]))
            for t in (.2,8.5,16.2,24.6):
                self.assertEqual(renderer.frame(t).size,(1080,1920))

    def test_original_graphic_has_no_claim_of_photography(self):
        story=dict(SAMPLE, **fetch_news.original_graphic_fields())
        _,photo,script=validate_story({"news":[story]})
        self.assertIsNone(photo)
        self.assertEqual(script["story"]["visual_type"],"original_graphic")
        self.assertIn("घटना की फोटो नहीं",generate_metadata(Path("."),story)["image_credits"][0])
        roles=["hook","reveal","explanation","ending"]
        timing={"duration_seconds":30,"sections":[{"role":role,"start":i*7.5,"end":(i+1)*7.5} for i,role in enumerate(roles)],
                "words":[{"role":role,"text":"परीक्षण","start":i*7.5+.1,"end":i*7.5+.5} for i,role in enumerate(roles)]}
        renderer=CinematicRenderer(script,timing,{},False,scenes_for(script,timing,False),caption_groups(timing["words"]))
        self.assertEqual(renderer.frame(12).size,(1080,1920))
        with self.assertRaises(ValueError):
            validate_story({"news":[dict(story,image="fake.jpg")]})

    def test_fit_20s_checks_natural_tempo_and_scales_word_boundaries(self):
        import subprocess, shutil
        if not shutil.which("ffmpeg"):
            self.skipTest("requires FFmpeg")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=330:duration=23","-c:a","libmp3lame",str(path/"narration.mp3")],check=True)
            timing={"duration_seconds":23,"words":[{"role":"hook","text":"जांच","start":2,"end":3}],
                    "sections":[{"role":"hook","start":0,"end":23}]}
            fit_narration(timing,path)
            self.assertEqual(timing["duration_seconds"],20)
            self.assertAlmostEqual(timing["words"][0]["start"],2*19.75/23,places=2)
            self.assertTrue((path/"captions.srt").exists())
            with self.assertRaises(RuntimeError):
                fit_narration(dict(timing,duration_seconds=70),path)

    def test_explainer_fetch_one_and_no_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);data=root/"data";data.mkdir()
            good=dict(SAMPLE,headline="चंद्रयान मिशन की जानकारी",_timestamp=fetch_news.datetime.now(fetch_news.timezone.utc).timestamp(),
                      published="test")
            bad=dict(good,headline="बहुत छोटी खबर",detail="संक्षेप",_timestamp=good["_timestamp"]+1)
            image_fields={key:"fixture" for key in ("image_source_url","image_page_url","image_author","image_license","image_license_url","image_attribution","image_relevance_evidence","image_title")}
            image_fields["image_sharealike"]=False
            paths={"BASE_DIR":root,"DATA_DIR":data,"OUTPUT_FILE":data/"news_data.json","SEO_FILE":data/"youtube_metadata.json",
                   "HISTORY_FILE":data/"news_history.json","OUTPUT_DIR":root/"output","IMAGE_DIR":root/"output/news_images",
                   "POSTER_DIR":root/"output/posters","VIDEO_FILE":root/"output/daily_news_short.mp4","REVIEW_FILE":root/"output/review_report.md",
                   "LEGACY_POSTER_FILE":root/"output/daily_news_poster.png","REJECTION_LOG_FILE":data/"image_rejection_log.json"}
            paths["HISTORY_FILE"].write_text('{"headlines":["previous story"]}',encoding="utf-8")
            with patch.multiple(fetch_news,**paths),patch.object(fetch_news,"RSS_FEEDS",[("Fixture","भारत","https://example.invalid/feed")]), \
                patch.object(fetch_news,"fetch_feed",return_value=[bad,good]),patch.object(fetch_news,"prefetch_queries"), \
                patch.object(fetch_news,"search_queries",return_value=[]),patch.object(fetch_news,"story_mapping",return_value={}), \
                patch.object(fetch_news,"select_image",return_value=image_fields) as select:
                fetch_news._run(explainer=True)
                select.assert_called_once()
            saved=json.loads(paths["OUTPUT_FILE"].read_text())
            self.assertEqual([x["headline"] for x in saved["news"]],[good["headline"]])
            self.assertEqual(json.loads(paths["HISTORY_FILE"].read_text()),{"headlines":["previous story"]})

if __name__=="__main__":
    unittest.main()

