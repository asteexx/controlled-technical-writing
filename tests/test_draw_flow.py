"""Tests for scripts/draw_flow.py and the diagram of README.md.

Run from the skill directory:
    python -m unittest discover -s tests -v
Only the Python standard library is necessary.
"""

from __future__ import annotations

import copy
import io
import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ElementTree
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import draw_flow  # noqa: E402

DIAGRAM = ROOT / "assets" / "diagrams" / "how-it-works"
SPEC = json.loads(Path(f"{DIAGRAM}.json").read_text(encoding="utf-8"))
SVG = "{http://www.w3.org/2000/svg}"


def changed(change) -> dict:
    spec = copy.deepcopy(SPEC)
    change(spec)
    return spec


class DrawFlowTest(unittest.TestCase):
    def assert_error(self, message: str, change) -> None:
        with self.assertRaises(draw_flow.SpecError) as raised:
            draw_flow.draw(changed(change))
        self.assertIn(message, str(raised.exception))

    def test_files_of_the_readme_are_current(self) -> None:
        """If this test fails: python scripts/draw_flow.py assets/diagrams/how-it-works.json --output assets/diagrams/how-it-works"""
        for theme, image in draw_flow.draw(SPEC).items():
            self.assertEqual(image, Path(f"{DIAGRAM}-{theme}.svg").read_text(encoding="utf-8"), theme)

    def test_readme_shows_the_diagram(self) -> None:
        image = draw_flow.draw(SPEC)["light"]
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(draw_flow.markdown("assets/diagrams/how-it-works", SPEC, image), readme)

    def test_themes_are_different_only_in_the_colors(self) -> None:
        light, dark = (re.sub(r"<style>.*?</style>", "", image, flags=re.S) for image in draw_flow.draw(SPEC).values())
        self.assertEqual(light, dark)

    def test_all_elements_are_in_the_picture(self) -> None:
        root = ElementTree.fromstring(draw_flow.draw(SPEC)["light"])
        right, bottom = float(root.get("width", "0")), float(root.get("height", "0"))
        cards = 0
        for element in root.iter():
            if element.tag == f"{SVG}rect":
                cards += "card" in (element.get("class") or "").split()
                self.assertLessEqual(float(element.get("x", "0")) + float(element.get("width", "0")), right)
                self.assertLessEqual(float(element.get("y", "0")) + float(element.get("height", "0")), bottom)
            if element.tag == f"{SVG}text" and element.get("textLength"):
                self.assertLessEqual(float(element.get("x", "0")) + float(element.get("textLength", "0")), right)
                self.assertLessEqual(float(element.get("y", "0")), bottom)
        self.assertEqual(len(SPEC["steps"]), cards)

    def test_text_of_the_reader_is_escaped(self) -> None:
        image = draw_flow.draw(changed(lambda s: s["steps"][3]["card"].update(text="Use <file> & [[a < b]].")))["light"]
        ElementTree.fromstring(image)
        self.assertIn("&lt;file&gt; &amp;", image)

    def test_punctuation_stays_with_its_mark(self) -> None:
        self.assertEqual([[("18%", "key"), (",", "")], [("then", "")]], draw_flow.units("[[18%]], then"))
        self.assertEqual([[("embarrassing!!", "gone")], [("now", "")]], draw_flow.units("[-embarrassing!!-] now"))

    def test_accented_letters_have_the_width_of_the_base_letter(self) -> None:
        self.assertEqual(draw_flow.width("restauracion", 15), draw_flow.width("restauración", 15))

    def test_the_content_rules(self) -> None:
        self.assert_error("no card", lambda s: s["steps"][1].pop("card"))
        self.assert_error("3 to 8 steps", lambda s: s.update(steps=s["steps"][:2]))
        self.assert_error("not more than 6 lines", lambda s: s["steps"][3]["card"].update(text=["x"] * 7))
        self.assert_error("more than 4 words", lambda s: s["loop"].update(label="Correct the text one more time"))
        self.assert_error("legend", lambda s: s["legend"].pop("bad"))
        self.assert_error("two steps have the same name", lambda s: s["steps"][1].update(name="Your notes"))

    def test_incorrect_specifications_give_a_message(self) -> None:
        self.assert_error("not closed", lambda s: s["steps"][3]["card"].update(text="From [[09:10"))
        self.assert_error("no step has the name", lambda s: s["loop"].update(to="Nothing"))
        self.assert_error("later step", lambda s: s["loop"].update({"from": "Your notes"}))
        self.assert_error("exactly one", lambda s: s["steps"][1]["card"].update(text="x"))
        self.assert_error("too long", lambda s: s["steps"][1].update(name="w" * 60))
        for change in (
            lambda s: s.update(steps=["a", "b", "c"]),
            lambda s: s.update(loop="x"),
            lambda s: s.update(legend=["a"]),
            lambda s: s["steps"][1].update(tool=5),
            lambda s: s["steps"][3]["card"].update(text=5),
            lambda s: s["steps"][1]["card"].update(items="abc"),
            lambda s: s["steps"][2]["card"].update(rows=[[1, "x"]]),
        ):
            self.assert_error("", change)

    def test_command_line(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            spec, output = Path(directory) / "spec.json", Path(directory) / "new" / "flow"
            spec.write_text(json.dumps(SPEC), encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(0, draw_flow.main([str(spec), "--output", str(output)]))
            self.assertIn("<picture>", out.getvalue())
            self.assertEqual(["flow-dark.svg", "flow-light.svg"], sorted(path.name for path in output.parent.iterdir()))
            spec.write_text("[]", encoding="utf-8")
            with redirect_stderr(io.StringIO()):
                self.assertEqual(2, draw_flow.main([str(spec), "--output", str(output)]))

    def test_example_of_the_help_text(self) -> None:
        """The example in the description of the script is a correct specification."""
        text = draw_flow.__doc__ or ""
        example = text[text.index("    {\n") : text.index("\n    }\n") + len("\n    }\n")]
        self.assertEqual({"light", "dark"}, set(draw_flow.draw(json.loads(example))))


if __name__ == "__main__":
    unittest.main()
