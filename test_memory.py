import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path


class MemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Load a copy of memory.py so its database is in a temporary folder.
        cls.temp_dir = tempfile.TemporaryDirectory()
        copied_file = Path(cls.temp_dir.name) / "memory.py"
        shutil.copy2(Path(__file__).with_name("memory.py"), copied_file)

        spec = importlib.util.spec_from_file_location("test_backend", copied_file)
        cls.memory = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.memory)

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    def setUp(self):
        collection_name = "test_" + self.memory.uuid.uuid4().hex
        self.memory.collection = self.memory.client.create_collection(
            name=collection_name
        )

    def test_empty_database_returns_none(self):
        result = self.memory.search_facts("What music do I like?")
        self.assertIsNone(result)

    def test_dog_question_returns_dog_fact(self):
        self.memory.add_fact("I like listening to jazz music.")
        dog = self.memory.add_fact("My dog likes listening to rock music.")

        result = self.memory.search_facts("What music does my dog like?")

        self.assertEqual(result["id"], dog["id"])

    def test_owner_question_returns_owner_fact(self):
        owner = self.memory.add_fact("I like listening to jazz music.")
        self.memory.add_fact("My dog likes listening to rock music.")

        result = self.memory.search_facts(
            "What type of music does the owner prefer?"
        )

        self.assertEqual(result["id"], owner["id"])
    
    def test_unrelated_question_returns_no_memory(self):
        self.memory.add_fact("My dog likes listening to rock music.")

        result = self.memory.search_facts("What is my passport number?")

        self.assertIsNone(result)

    def test_update_replaces_old_fact(self):
        saved = self.memory.add_fact("My favorite drink is matcha.")

        self.memory.update_fact(saved["id"], "My favorite drink is coffee.")

        facts = self.memory.list_facts()
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["id"], saved["id"])
        self.assertEqual(facts[0]["fact"], "My favorite drink is coffee.")

    def test_related_memory_must_answer_the_requested_detail(self):
        saved = self.memory.add_fact("I walk my dog every morning.")

        answer = self.memory.search_facts("When do I walk my dog?")
        self.assertEqual(answer["id"], saved["id"])

        self.assertIsNone(
            self.memory.search_facts("How far do I walk my dog?")
        )

    def test_sport_preference_is_recalled_with_qualification(self):
        saved = self.memory.add_fact("I love football")
        result = self.memory.search_facts("What sport do I play?")
        self.assertIsNotNone(result)
        self.assertEqual(result["id"], saved["id"])
        self.assertEqual(result["relation"], "related")
        self.assertIn("I love football", result["answer"])
        self.assertIn("haven't saved whether", result["answer"])

    def test_artist_survives_generic_pet_music_distractor(self):
        saved = self.memory.add_fact("I like The Weeknd's music.")
        self.memory.add_fact("My dog likes listening to music.")
        for question in ("What music do I listen to?", "What artist do I like?"):
            with self.subTest(question=question):
                result = self.memory.search_facts(question)
                self.assertIsNotNone(result)
                self.assertEqual(result["id"], saved["id"])

    def test_single_wrong_subject_is_not_accepted(self):
        self.memory.add_fact("My dog loves football.")
        self.assertIsNone(self.memory.search_facts("What sport do I play?"))

    def test_generic_music_preference_does_not_invent_artist(self):
        self.memory.add_fact("I like listening to music.")
        self.assertIsNone(self.memory.search_facts("What artist do I like?"))

    def test_conflicting_answers_are_not_arbitrarily_selected(self):
        self.memory.add_fact("My dog's name is Luna.")
        self.memory.add_fact("My dog's name is Astro.")
        self.assertIsNone(self.memory.search_facts("What is my dog's name?"))

    def test_paraphrased_direct_sport_recall(self):
        saved = self.memory.add_fact("I play basketball every weekend.")
        result = self.memory.search_facts("Which sport do I play?")
        self.assertIsNotNone(result)
        self.assertEqual(result["id"], saved["id"])
        self.assertEqual(result["relation"], "direct")

    def test_conditional_sweet_survives_drink_distractors(self):
        saved = self.memory.add_fact("Chocolate is my favorite, but only on Fridays.")
        self.memory.add_fact("My favorite drink is matcha.")
        self.memory.add_fact("My favorite drink is coffee.")
        result = self.memory.search_facts("What's my favorite sweet?")
        self.assertIsNotNone(result)
        self.assertEqual(result["id"], saved["id"])
        self.assertIn(saved["fact"], result["answer"])
        self.assertIn("only on Fridays", result["answer"])

    def test_seasonal_category_preference_retains_condition(self):
        saved = self.memory.add_fact("Mango ice cream is my favorite during summer.")
        result = self.memory.search_facts("What is my favorite dessert?")
        self.assertIsNotNone(result)
        self.assertEqual(result["id"], saved["id"])
        self.assertIn("during summer", result["answer"])

    def test_conditional_pet_preference_is_not_owners_preference(self):
        self.memory.add_fact("My dog's favorite treat is peanut butter, but only after walks.")
        self.assertIsNone(self.memory.search_facts("What's my favorite sweet?"))

    def test_negated_preference_does_not_supply_favorite(self):
        self.memory.add_fact("Chocolate is not my favorite sweet.")
        self.assertIsNone(self.memory.search_facts("What's my favorite sweet?"))
