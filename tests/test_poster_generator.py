import tempfile
import unittest
from pathlib import Path

from PIL import Image
from poster_generator import edition_date, fit_text, render_poster, supporting_points


class PosterGeneratorTests(unittest.TestCase):
    def test_date_is_indian_local_time(self):
        self.assertEqual(edition_date("2026-12-14T19:00:00+00:00"), "15 दिसंबर 2026")

    def test_summary_uses_only_supplied_sentences(self):
        self.assertEqual(supporting_points("पहली जानकारी। दूसरी जानकारी।", "शीर्षक"),
                         ["पहली जानकारी।", "दूसरी जानकारी।"])
        self.assertEqual(supporting_points("शीर्षक", "शीर्षक"), [])

    def test_long_mixed_language_news_fits_and_renders_at_target_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            photo = Path(tmp) / "fixture.jpg"
            Image.new("RGB", (1280, 720), "#526a85").save(photo)
            item = {
                "headline": "उत्तर प्रदेश में शिक्षा विभाग की भर्ती प्रक्रिया के संबंध में अभ्यर्थियों के लिए जारी महत्वपूर्ण सूचना, जानिए आवेदन और परीक्षा से जुड़े सभी निर्देश",
                "detail": "उम्मीदवारों से कहा गया है कि वे आधिकारिक वेबसाइट पर जारी निर्देशों को ध्यानपूर्वक पढ़ें और निर्धारित समय सीमा के भीतर आवेदन पूरा करें। विभाग ने आवेदन प्रक्रिया से जुड़े विवरण और आवश्यक दस्तावेजों की जानकारी अलग से उपलब्ध कराई है। आवेदन के बाद उम्मीदवार अपने विवरण की जांच करें।",
                "category": "शिक्षा",
                "publisher": "Fixture source",
                "image_path": photo,
            }
            poster = render_poster(item, 1, 2, "2026-12-14")
            self.assertEqual(poster.size, (1080, 1920))
            self.assertEqual(poster.mode, "RGB")
            item.update(headline="UP PCS परीक्षा", detail="UP PCS परीक्षा")
            self.assertEqual(render_poster(item, 2, 2, "2026-12-14").size, (1080, 1920))

    def test_long_identifier_wraps_within_headline_bounds(self):
        size, line_height, groups, used = fit_text(["X" * 130], 83, 33, True, 910, 308)
        self.assertEqual("".join(groups[0]), "X" * 130)
        self.assertLessEqual(used, 308)


if __name__ == "__main__":
    unittest.main()
