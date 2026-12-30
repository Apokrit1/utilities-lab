import io
import unittest
from zipfile import ZipFile
from batch_tts import split_text, make_archive

class TestCore(unittest.TestCase):
    def test_sentences(self):
        self.assertEqual(split_text("One. Two? Three!", "Sentences"), ["One.", "Two?", "Three!"])
        self.assertEqual(split_text("Αυτό είναι ένα. Τι κάνεις; Καλά!", "Sentences"), ["Αυτό είναι ένα.", "Τι κάνεις;", "Καλά!"])
    def test_modes(self):
        self.assertEqual(split_text("one\n\n two", "New lines"), ["one","two"])
        self.assertEqual(split_text("one, two,  ,three", "Commas"), ["one","two","three"])
        self.assertEqual(split_text("A. B!", "Full text"), ["A. B!"])
        self.assertEqual(split_text("  ", "Full text"), [])
    def test_limits(self):
        with self.assertRaises(ValueError):
            split_text("a" * 100001, "Full text")
        with self.assertRaises(ValueError):
            split_text("\n".join(["a"] * 501), "New lines")
    def test_archive(self):
        archive=make_archive([(1,"Test",b"sample audio bytes","Ready"),(2,"=formula",None,"Failed: Test")],"en-GB",-8,0,0)
        with ZipFile(io.BytesIO(archive)) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.namelist(), ["clip_0001.mp3","index.csv"])
            self.assertEqual(z.read("clip_0001.mp3"), b"sample audio bytes")
            content=z.read("index.csv").decode("utf-8-sig")
            self.assertIn("Failed: Test", content)
            self.assertIn("'=formula", content)

if __name__ == "__main__":
    unittest.main()
