import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from recallary import Memory
from recallary.cli import main
from recallary.memory import DAY

EXAMPLE = Path(__file__).parent.parent / "examples" / "ann.jsonl"


class Notes(unittest.TestCase):
    def setUp(self):
        self.now = 1000 * DAY
        self.memory = Memory(":memory:", clock=lambda: self.now)
        self.addCleanup(self.memory.close)

    def texts(self, query, scope="ann", **options):
        return [h.note.text for h in self.memory.search(scope, query, **options)]

    def test_new_fact_replaces_the_old_one_and_history_stays(self):
        self.memory.add("ann", "Lives in Lyon", "city")
        self.now += 10 * DAY
        self.assertEqual(self.memory.add("ann", "Lives in Porto", "city")[1], "replaced")
        self.assertEqual(self.texts("lives city"), ["Lives in Porto"])
        self.assertEqual(self.texts("lives city", at=self.now - DAY), ["Lives in Lyon"])
        self.assertEqual([n.text for n in self.memory.history("ann", "city")], ["Lives in Lyon", "Lives in Porto"])

    def test_repeating_makes_a_note_fresh_again(self):
        first, _ = self.memory.add("ann", "Prefers trains")
        self.now += 90 * DAY
        again, outcome = self.memory.add("ann", "prefers trains!")
        self.assertEqual((again.id, outcome, again.times, again.seen), (first.id, "repeated", 2, self.now))

    def test_scopes_never_mix(self):
        self.memory.add("ann", "Secret plan", "plan")
        self.memory.add("bob", "Other plan", "plan")
        self.assertEqual(self.texts("plan", "bob"), ["Other plan"])
        self.assertEqual(self.texts("secret", "bob"), [])
        self.assertEqual(self.memory.forget("bob", everything=True), 1)
        self.assertEqual(self.texts("plan"), ["Secret plan"])

    def test_ranking(self):
        self.memory.add("ann", "Likes jazz concerts")
        self.now += 300 * DAY
        self.memory.add("ann", "Likes rock concerts")
        self.assertEqual(self.texts("concerts")[0], "Likes rock concerts")
        self.assertEqual(self.texts("jazz concerts")[0], "Likes jazz concerts")
        self.assertEqual(self.texts("concert liked", limit=1), ["Likes rock concerts"])

    def test_expired_notes_are_not_used(self):
        self.memory.add("ann", "Needs a hotel", days=5)
        self.now += 5 * DAY
        self.assertEqual(self.texts("hotel"), [])
        self.assertEqual(self.memory.add("ann", "Needs a hotel")[1], "new")

    def test_context_keeps_to_its_budget(self):
        for i in range(50):
            self.memory.add("ann", f"Fact number {i} about trains")
        block = self.memory.context("ann", "trains", tokens=60)
        self.assertLessEqual(len(block), 240)
        self.assertGreater(block.count("\n"), 2)

    def test_forgotten_text_is_gone_from_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "db")
            memory = Memory(path)
            memory.add("ann", "zanzibar 4471", "pin")
            memory.add("ann", "zanzibar 9920", "pin")
            self.assertIn(b"zanzibar", path.read_bytes())
            self.assertEqual(memory.forget("ann", key="pin"), 2)
            memory.close()
            self.assertNotIn(b"zanzibar", path.read_bytes())

    def test_strange_queries_are_safe(self):
        self.memory.add("ann", "Likes tea")
        for query in ('"', "tea OR", "tea*) NEAR(", "", "the of", "text:tea"):
            self.memory.search("ann", query)
        self.assertEqual(self.texts('tea" OR "x'), ["Likes tea"])
        for bad in ({"text": " "}, {"text": "x", "importance": 2}):
            with self.assertRaises(ValueError):
                self.memory.add("ann", **bad)
        with self.assertRaises(ValueError):
            self.memory.forget("ann")


class CommandLine(unittest.TestCase):
    def test_example(self):
        with tempfile.TemporaryDirectory() as folder:
            def cli(*args):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    code = main(["--db", str(Path(folder, "db")), "--scope", "ann", "--today", "2026-10-10", *args])
                return code, out.getvalue()

            self.assertEqual(cli("load", str(EXAMPLE))[1], "5 new, 1 repeated, 1 replaced\n")
            self.assertTrue(cli("search", "Which city is home?")[1].split("\n")[0].endswith("Ann moved to Porto"))
            self.assertIn("Ann lives in Lyon", cli("search", "home city", "--at", "2026-05-01")[1])
            self.assertIn("2026-09-01 to now", cli("history", "home city")[1])
            self.assertIn("quiet hotel", cli("context", "hotel by train")[1])
            self.assertEqual(cli("forget", "--key", "home city")[1], "forgot 2 notes\n")
            self.assertEqual(cli("add", " ")[0], 2)


if __name__ == "__main__":
    unittest.main()
