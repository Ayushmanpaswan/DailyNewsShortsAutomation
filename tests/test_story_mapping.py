import unittest

from licensed_images import _relevance, search_queries, story_mapping


class StoryMappingTests(unittest.TestCase):
    def test_hindi_person_and_event_make_focused_query(self):
        item = {"headline": "प्रधानमंत्री नरेंद्र मोदी की जापान यात्रा", "detail": "भारत के प्रधानमंत्री नरेंद्र मोदी आधिकारिक दौरे पर गए।"}
        mapping = story_mapping(item)
        self.assertEqual(mapping["status"], "ready")
        self.assertIn("Narendra Modi official visit", search_queries(item))
        self.assertNotIn("India news", search_queries(item))

    def test_indian_institutions_places_and_medical_topics_are_explicit(self):
        item = {"headline": "एम्स दिल्ली में टीबी जांच अभियान", "detail": "अस्पताल में मरीजों की जांच और टीकाकरण हुआ।"}
        mapping = story_mapping(item)
        self.assertCountEqual(mapping["entity_terms"], ["AIIMS", "Delhi"])
        self.assertIn("AIIMS tuberculosis", mapping["queries"])
        self.assertIn("AIIMS hospital", mapping["queries"])
        self.assertIn("AIIMS vaccination", mapping["queries"])

    def test_city_name_is_not_a_fire_event(self):
        mapping = story_mapping({"headline": "आगरा में नई योजना", "detail": "आगरा की जानकारी"})
        self.assertNotIn("fire", mapping["context_terms"])

    def test_missing_sides_are_auditable(self):
        entity_only = story_mapping({"headline": "राहुल गांधी ने बयान दिया", "detail": "नई दिल्ली में पत्रकारों से बात की।"})
        self.assertEqual(entity_only["status"], "rejected")
        self.assertIn("event/context", entity_only["rejection_reason"])
        context_only = story_mapping({"headline": "भारी बारिश से बाढ़", "detail": "कई इलाकों में पानी भर गया।"})
        self.assertEqual(context_only["status"], "rejected")
        self.assertIn("entity", context_only["rejection_reason"])

    def test_relevance_requires_both_independent_metadata_matches(self):
        item = {"headline": "इसरो का प्रक्षेपण", "detail": "इसरो ने प्रक्षेपण की तैयारी की।"}
        metadata = {"ObjectName": {"value": "Indian Space Research Organisation"}, "ImageDescription": {"value": "rocket"}}
        page = {"title": "File:ISRO rocket.jpg", "categories": []}
        self.assertIsNone(_relevance(item, page, metadata))
        metadata["ImageDescription"] = {"value": "Indian Space Research Organisation launch"}
        self.assertIsNotNone(_relevance(item, page, metadata))

    def test_recent_rss_variants_have_explicit_focused_pairs(self):
        stories = [
            {"headline": "शाहरुख-काजोल के गाने पर झूमी जॉर्जिया की लड़की", "detail": "शाहरुख-काजोल के गाने पर डांस वाले वीडियो पर व्यूज आए।"},
            {"headline": "बहरीन में अमेरिकी रडार पर हमला; ईरान का दावा", "detail": "ईरान की IRGC ने हमले का दावा किया।"},
            {"headline": "दिल्ली से पटना इलेक्ट्रिक कार लॉन्च", "detail": "BYD के सब-ब्रांड डेंजा ने नई इलेक्ट्रिक SUV लॉन्च की।"},
            {"headline": "ओला पर एक्शन, CCPA ने ठोका जुर्माना", "detail": "केंद्रीय उपभोक्ता संरक्षण प्राधिकरण ने ANI Technologies पर जुर्माना लगाया।"},
        ]
        for item in stories:
            mapping = story_mapping(item)
            self.assertEqual(mapping["status"], "ready", item["headline"])
            self.assertTrue(search_queries(item), item["headline"])

    def test_generic_metadata_matches_are_rejected_as_insufficiently_specific(self):
        cases = [
            (
                {"headline": "बहरीन में अमेरिकी अर्ली-वॉर्निंग रडार पर हमला; ईरान का दावा", "detail": "ईरान की IRGC ने सिरिक में टेलीकॉम टावर पर हमले का दावा किया।"},
                {"title": "File:United States attack.jpg", "categories": []},
                {"ObjectName": {"value": "United States attack"}, "ImageDescription": {"value": "United States attack"}},
            ),
            (
                {"headline": "दिल्ली से पटना इलेक्ट्रिक कार लॉन्च", "detail": "BYD के सब-ब्रांड Denza N8 ने नई इलेक्ट्रिक SUV लॉन्च की।"},
                {"title": "File:Delhi electric vehicle charging.jpg", "categories": []},
                {"ObjectName": {"value": "Delhi electric vehicle charging"}, "ImageDescription": {"value": "Electric vehicle charging station in Delhi"}},
            ),
            (
                {"headline": "छठ पूजा पर दिल्ली ट्रैफिक पुलिस की एडवाइजरी", "detail": "दिल्ली में ट्रैफिक एडवाइजरी जारी हुई।"},
                {"title": "File:Chhath Puja in Delhi.jpg", "categories": []},
                {"ObjectName": {"value": "Chhath Puja in Delhi"}, "ImageDescription": {"value": "Chhath Puja at a Delhi ghat"}},
            ),
        ]
        for item, page, metadata in cases:
            self.assertIsNone(_relevance(item, page, metadata), item["headline"])

    def test_india_g7_story_rejects_unrelated_prime_minister_photo(self):
        item = {
            "headline": "भारत ने वैश्विक व्यापार में जमाई धमक, पीएम मोदी ने सभी सात G7 देशों के साथ किए व्यापार समझौते",
            "detail": "भारत के प्रधानमंत्री नरेंद्र मोदी ने व्यापार समझौतों पर बातचीत की।",
        }
        page = {"title": "File:Visit of Gyula Horn, Hungarian Prime Minister, to the EC.jpg", "categories": []}
        metadata = {
            "ImageDescription": {"value": "Gyula Horn and Jacques Santer. Talks centered on bilateral relations between the EU and Hungary."},
        }
        self.assertNotIn("Prime Minister talks", search_queries(item))
        self.assertIn("trade agreement", story_mapping(item)["context_terms"])
        self.assertIn("G7", story_mapping(item)["story_anchor_terms"])
        self.assertIsNone(_relevance(item, page, metadata))
        self.assertIsNone(_relevance(item, {"title": "File:Narendra Modi talks.jpg"}, {}))
        self.assertIsNone(_relevance(item, {"title": "File:Narendra Modi trade agreement with Australia.jpg"}, {}))
        self.assertIsNotNone(_relevance(item, {"title": "File:Narendra Modi discusses G7 trade agreements.jpg"}, {}))

    def test_generic_prime_minister_without_named_entity_is_not_enough(self):
        item = {"headline": "पीएम ने बातचीत की", "detail": "प्रधानमंत्री ने बैठक की।"}
        self.assertEqual(story_mapping(item)["status"], "rejected")

    def test_story_specific_metadata_matches_still_pass(self):
        cases = [
            (
                {"headline": "बहरीन में अमेरिकी अर्ली-वॉर्निंग रडार पर हमला; ईरान का दावा", "detail": "ईरान की IRGC ने सिरिक में टेलीकॉम टावर पर हमले का दावा किया।"},
                {"title": "File:Bahrain radar attack.jpg", "categories": []},
                {"ObjectName": {"value": "Bahrain early-warning radar attack"}, "ImageDescription": {"value": "Iran attack on Bahrain early-warning radar"}},
            ),
            (
                {"headline": "दिल्ली से पटना इलेक्ट्रिक कार लॉन्च", "detail": "BYD के सब-ब्रांड Denza N8 ने नई इलेक्ट्रिक SUV लॉन्च की।"},
                {"title": "File:Denza electric vehicle launch.jpg", "categories": []},
                {"ObjectName": {"value": "Denza N8 electric vehicle launch"}, "ImageDescription": {"value": "BYD Denza N8 launch"}},
            ),
            (
                {"headline": "छठ पूजा पर दिल्ली ट्रैफिक पुलिस की एडवाइजरी", "detail": "दिल्ली में ट्रैफिक एडवाइजरी जारी हुई।"},
                {"title": "File:Delhi traffic advisory.jpg", "categories": []},
                {"ObjectName": {"value": "Delhi traffic advisory"}, "ImageDescription": {"value": "Traffic advisory in Delhi for Chhath Puja"}},
            ),
        ]
        for item, page, metadata in cases:
            self.assertIsNotNone(_relevance(item, page, metadata), item["headline"])


    def test_chhath_festival_stories_map_to_specific_entity_and_ritual(self):
        cases = [
            {"headline": "छठ पूजा 2026: 13 नवंबर को संध्या अर्घ्य", "detail": "छठ महापर्व के अवसर पर व्रती सूर्य को अर्घ्य देंगे।"},
            {"headline": "Chhath 2026 Live Chhath Songs", "detail": "छठ पूजा के पारंपरिक गीत और भजन।"},
        ]
        for item in cases:
            mapping = story_mapping(item)
            self.assertEqual(mapping["status"], "ready", item["headline"])
            self.assertIn("Chhath Puja", mapping["entity_terms"])
            self.assertTrue(mapping["context_terms"])

    def test_hindi_political_and_government_names_are_explicit(self):
        item = {
            "headline": "बिहार में परियोजना का उद्घाटन, नीतीश कुमार और NDA शामिल",
            "detail": "मुख्यमंत्री नीतीश कुमार ने कार्यक्रम में भाग लिया।"
        }
        mapping = story_mapping(item)
        self.assertEqual(mapping["status"], "ready")
        self.assertIn("Nitish Kumar", mapping["entity_terms"])
        self.assertIn("National Democratic Alliance", mapping["entity_terms"])
        self.assertIn("inauguration", mapping["context_terms"])

    def test_added_aliases_do_not_make_generic_festival_or_place_a_story_entity(self):
        item = {"headline": "दिल्ली की बड़ी खबर", "detail": "शहर में नया अपडेट जारी हुआ।"}
        mapping = story_mapping(item)
        self.assertEqual(mapping["status"], "rejected")



if __name__ == "__main__":
    unittest.main()

