import unittest

import fetch_news
import make_video


class TwoNewsShortTests(unittest.TestCase):
    def test_pipeline_selects_exactly_two_stories(self):
        self.assertEqual(fetch_news.MAX_NEWS, 2)

    def test_combined_video_duration_is_twelve_seconds(self):
        self.assertEqual(make_video.SECONDS_PER_NEWS, 6)
        self.assertEqual(fetch_news.MAX_NEWS * make_video.SECONDS_PER_NEWS, 12)

    def test_crossfade_duration(self):
        self.assertEqual(make_video.TRANSITION_SECONDS, 0.5)


if __name__ == "__main__":
    unittest.main()
