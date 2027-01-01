"""Tests for Spanish documents: language detection, word forms, linter, fact check, consistency check, and brief.

Each check has a bad sample (the check fires) and a good sample (it does not fire).

Run from the skill directory:
    python -m unittest discover -s tests -v
Only the Python standard library is necessary.
"""

from __future__ import annotations

import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import brief  # noqa: E402
import check  # noqa: E402
import check_consistency  # noqa: E402
import lint_text  # noqa: E402
from ctw.config import CONFIG_NAME, DEFAULT_CONFIG, load_config  # noqa: E402
from ctw.console import UsageError  # noqa: E402
from ctw.facts.compare import check as compare_texts  # noqa: E402
from ctw.languages import LANGUAGES, detect_language  # noqa: E402
from ctw.languages.shared import normalize_numbers  # noqa: E402
from ctw.languages.spanish import adjective_forms, normalize_prose_numbers, noun_forms, verb_address, verb_forms  # noqa: E402
from ctw.languages.spanish import LIMITS as SPANISH_LIMITS  # noqa: E402
from ctw.lint.engine import Linter  # noqa: E402
from ctw.lint.lexicon import Lexicon  # noqa: E402
from ctw.lint.report import Finding as LintFinding  # noqa: E402
from ctw.markdown import Document  # noqa: E402

SAMPLES = Path(__file__).resolve().parent / "samples"


def lint(text: str, **config) -> list[LintFinding]:
    merged = {**DEFAULT_CONFIG, "language": "es", **config}
    return Linter(Lexicon(merged), merged, config.get("mode") or "standard").run(Path("t.md"), text)


def rules(text: str, **config) -> set[str]:
    return {finding.rule for finding in lint(text, **config)}


def run(module, *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        code = module.main(list(argv))
    return code, out.getvalue()


class DetectionTest(unittest.TestCase):
    def test_samples(self) -> None:
        self.assertEqual("es", detect_language((SAMPLES / "es-clean.md").read_text(encoding="utf-8")))
        self.assertEqual("en", detect_language((SAMPLES / "clean.md").read_text(encoding="utf-8")))

    def test_skill_files_are_english(self) -> None:
        for path in [SKILL_DIR / "SKILL.md", SKILL_DIR / "README.md", *(SKILL_DIR / "references").glob("**/*.md")]:
            if path.parent.name in LANGUAGES and path.name != "rules.md":
                continue  # Tables of Spanish and German words
            self.assertEqual("en", detect_language(path.read_text(encoding="utf-8")), path.name)

    def test_code_does_not_count(self) -> None:
        text = "Run the command and read the output.\n\n```\necho el la los las de que para con\n```\n"
        self.assertEqual("en", detect_language(text))

    def test_marker_in_code_does_not_count(self) -> None:
        self.assertEqual("en", detect_language("Write `<!-- ctw-language: es -->` in the file."))
        self.assertEqual("es", detect_language("<!-- ctw-language: es -->\nTexto."))

    def test_short_text_is_english(self) -> None:
        self.assertEqual("en", detect_language("Hola mundo."))

    def test_order_of_option_marker_and_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.md"
            (Path(folder) / CONFIG_NAME).write_text('{"language": "en"}', encoding="utf-8")

            def language(*argv: str) -> str:
                return next(iter(json.loads(run(lint_text, str(path), "--format", "json", *argv)[1])["languages"].values()))

            path.write_text("El servicio de la API y la cola están en la red.\n", encoding="utf-8")
            self.assertEqual("en", language())
            path.write_text("<!-- ctw-language: es -->\nTexto.\n", encoding="utf-8")
            self.assertEqual("es", language())
            self.assertEqual("en", language("--language", "en"))

    def test_incorrect_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "c.json"
            path.write_text('{"language": "fr"}', encoding="utf-8")
            with self.assertRaises(UsageError):
                load_config(path)


class WordFormTest(unittest.TestCase):
    def test_verbs(self) -> None:
        forms = verb_forms("utilizar")
        for form in ("utilizar", "utiliza", "utilice", "utilizó", "utilizada", "utilizando", "utilícelo", "utilizarlo"):
            self.assertIn(form, forms)

    def test_nouns_and_adjectives(self) -> None:
        self.assertIn("sesiones", noun_forms("sesión"))
        self.assertEqual({"robusto", "robusta", "robustos", "robustas"}, adjective_forms("robusto"))
        self.assertIn("innovadora", adjective_forms("innovador"))

    def test_address(self) -> None:
        for word, address in (("Abra", "usted"), ("Ábralo", "usted"), ("abre", "tú"), ("abrir", "infinitive"),
                              ("Asegúrese", "usted"), ("haz", "tú"), ("casa", None), ("servicio", None)):
            self.assertEqual(address, verb_address(word), word)

    def test_words_with_the_form_of_a_reported_verb(self) -> None:
        """These correct words gave false findings on real documentation."""
        text = "El acceso al soporte tiene una apertura. La potencia tiene influencia en el uso de VS Code."
        self.assertEqual([], [f.match for f in lint(text) if f.rule != "VOC-10"])  # "VS" is an abbreviation


class LinterTest(unittest.TestCase):
    def test_samples(self) -> None:
        self.assertEqual([], lint((SAMPLES / "es-clean.md").read_text(encoding="utf-8")))
        found = rules((SAMPLES / "es-slop.md").read_text(encoding="utf-8"))
        expected = {"ESP-01", "ESP-02", "ESP-03", "GRM-03", "GRM-04", "GRM-05", "GRM-06", "GRM-10", "GRM-11", "PRO-01", "PRO-02",
                    "PUN-01", "SEN-02", "SLP-01", "SLP-03", "SLP-06", "SLP-07", "SLP-08", "SLP-10", "SLP-11", "SLP-14",
                    "SLP-15", "SLP-16", "SLP-17", "SLP-19", "SLP-20", "VOC-01"}
        self.assertEqual(set(), expected - found)

    def test_pairs(self) -> None:
        pairs = [
            ("GRM-04", "La solicitud es validada por el servidor.", "El servidor valida la solicitud."),
            ("GRM-05", "Es un archivo conteniendo la lista.", "Es un archivo que contiene la lista."),
            ("GRM-05", "El script falló, dejando archivos.", "El script falló y dejó archivos."),
            ("GRM-08", "El equipo debería cambiar el puerto.", "El equipo debe cambiar el puerto."),
            ("GRM-10", "Asegúrese que el puerto está abierto.", "Asegúrese de que el puerto está abierto."),
            ("GRM-11", "Compruebe el estado del mismo.", "Compruebe el estado del mismo servicio."),
            ("VOC-02", "El uso está por encima de 80.", "El uso es más de 80."),
            ("VOC-10", "El valor del SLO es correcto con el XYZ.", "El objetivo de entrega (XYZ, por sus siglas) es fijo. El XYZ no cambia."),
            ("VOC-12", "Los usuarios/as leen la guía.", "El equipo lee la guía."),
            ("VOC-13", "Use un cliente, p. ej. el oficial.", "Use un cliente, por ejemplo el oficial."),
            ("VOC-14", "La API soporta el formato JSON.", "La API admite el formato JSON."),
            ("PUN-03", "Copie los archivo(s).", "Copie los archivos."),
            ("SLP-10", "Guarda los datos, lo que garantiza la calidad.", "Guarda los datos cada hora."),
            ("ESP-02", "Cuál es el límite?", "¿Cuál es el límite?"),
            ("ESP-03", "Hay 30.000 filas.", "Hay 30 000 filas."),
            ("LST-01", "El sistema tiene la API, la cola, la base y el panel.", "El sistema tiene la API, la cola y la base."),
        ]
        for rule, bad, good in pairs:
            with self.subTest(rule=rule, bad=bad):
                self.assertIn(rule, rules(bad))
                self.assertNotIn(rule, rules(good))

    def test_steps(self) -> None:
        self.assertIn("SEN-02", rules("Lista:\n\n1. Abra el archivo y guarde la copia.\n2. Cierre el archivo.\n"))
        self.assertIn("PRO-02", rules("Lista:\n\n1. Reinicie el servicio si la prueba falla.\n2. Cierre el archivo.\n"))
        good = rules("Lista:\n\n1. Si la prueba falla, reinicie el servicio.\n2. Compruebe si el puerto está abierto.\n")
        self.assertFalse(good & {"SEN-02", "PRO-02"})

    def test_one_form_of_address(self) -> None:
        for steps in (("Abra", "Cierre"), ("Abre", "Cierra"), ("Abrir", "Cerrar")):
            self.assertNotIn("ESP-01", rules(f"Lista:\n\n1. {steps[0]} el archivo.\n2. {steps[1]} el archivo.\n"))
        self.assertIn("ESP-01", rules("Lista:\n\n1. Abra el archivo.\n2. Cerrar el archivo.\n"))

    def test_sentence_limits(self) -> None:
        def text(count: int) -> str:
            return " ".join(["dato"] * count) + ".\n"

        self.assertNotIn("SEN-01", rules(text(33)))
        self.assertIn("SEN-01", rules(text(34)))
        self.assertIn("SEN-01", rules(text(29), profile="strict"))
        self.assertIn("SEN-01", rules("1. Abra " + text(28)))
        self.assertIn("SEN-01", rules(text(31), language="en"))

    def test_specification_mode(self) -> None:
        self.assertIn("TXT-03", rules("El cliente DEBE enviar el token."))
        self.assertNotIn("TXT-03", rules("El cliente DEBE enviar el token.", mode="specification"))
        self.assertIn("TXT-03", rules("El cliente debería enviar el token.", mode="specification"))

    def test_english_lists_do_not_apply(self) -> None:
        self.assertEqual(set(), rules("El plan robust y seamless."))
        self.assertIn("SLP-01", rules("A robust plan.", language="en"))

    def test_quotations_are_not_checked(self) -> None:
        self.assertEqual(set(), rules("El mensaje es «Cabe destacar que falla»."))


class FactTest(unittest.TestCase):
    ENGLISH = ("The outage was on November 12, 2026. 18% of the requests failed. The queue had 6,400 messages. "
               "The restore takes 45 minutes. The limit is 99.9%. The load was 1,800,000 rows.")
    SPANISH = ("La interrupción fue el 12 de noviembre de 2026. El 18 % de las solicitudes falló. La cola tenía 6400 mensajes. "
               "La restauración dura 45 minutos. El límite es el 99,9 %. La carga era de 1.800.000 filas.")

    def test_same_values_in_two_languages(self) -> None:
        self.assertEqual([], compare_texts([("en", self.ENGLISH)], ("es", self.SPANISH)))

    def test_changed_values(self) -> None:
        changed = self.SPANISH.replace("6400", "6 500").replace("12 de noviembre", "13 de noviembre")
        found = compare_texts([("en", self.ENGLISH)], ("es", changed))
        self.assertEqual({"invented", "lost"}, {f.check for f in found})
        self.assertEqual(4, len(found))

    def test_numbers(self) -> None:
        for text, expected in (("1.800", "1800"), ("1 800", "1800"), ("30\u00a0000", "30000"), ("99,9 %", "99.9 %"), ("2.500,75", "2500.75"),
                               ("0,125", "0.125"), ("0.125", "0.125"), ("1,800", "1,800"), ("192.168.100.100", "192.168.100.100"),
                               ("v1.200.300", "v1.200.300")):
            self.assertEqual(expected, normalize_numbers(text), text)
        self.assertEqual("`1.800` 1800", normalize_prose_numbers("`1.800` 1.800"))

    def test_statements_in_one_language(self) -> None:
        output = "El equipo cambia la contraseña del administrador cada mes."
        self.assertIn("unsupported", {f.check for f in compare_texts([("a", self.SPANISH)], ("b", output))})
        self.assertEqual([], compare_texts([("a", self.SPANISH)], ("b", self.SPANISH)))

    def test_report_names_the_checks_that_did_not_run(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder) / "en.md", Path(folder) / "es.md"
            source.write_text(self.ENGLISH, encoding="utf-8")
            output.write_text(self.SPANISH, encoding="utf-8")
            _, text = run(check, str(output), "--source", str(source), "--max-growth", "15")
            self.assertIn("Language: Spanish.", text)
            self.assertIn("Not run: sentences and length (the sources have another language)", text)
            _, text = run(check, str(output), "--source", str(output))
            self.assertNotIn("Not run", text)


class ConsistencyTest(unittest.TestCase):
    def found(self, text: str) -> list[str]:
        return [f.check for f in check_consistency.check_counts("t", Document(text), "es")]

    def test_counts(self) -> None:
        self.assertEqual(["CON-01"], self.found("El sistema tiene tres servicios:\n\n- API\n- Cola\n"))
        self.assertEqual([], self.found("El sistema tiene dos servicios:\n\n- API\n- Cola\n"))
        self.assertEqual([], self.found("Dos de los 20 informes tienen errores:\n\n- A\n- B\n"))


class SkillTextTest(unittest.TestCase):
    RULES = (SKILL_DIR / "references" / "es" / "rules.md").read_text(encoding="utf-8")

    def test_rules_have_no_errors(self) -> None:
        found = lint(self.RULES, language="en")
        self.assertEqual([], [f"{f.line}: {f.rule} {f.match}" for f in found if f.severity == "error"])

    def test_limits_in_the_text(self) -> None:
        standard, strict = SPANISH_LIMITS["standard"], SPANISH_LIMITS["strict"]
        self.assertIn(f"| Sentence in an instruction or a risk notice | {standard[0]} words | {strict[0]} words |", self.RULES)
        self.assertIn(f"| Sentence in information text, a note, or a table cell | {standard[1]} words | {strict[1]} words |", self.RULES)
        skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(f"{standard[0]} and {standard[1]} words for each sentence ({strict[0]} and {strict[1]} in the strict profile)", skill)
        readme = (SKILL_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"{standard[0]} and {standard[1]} words in the standard profile, and {strict[0]} and {strict[1]} words", readme)

    def test_correct_examples_have_no_findings_of_their_rule(self) -> None:
        """In the tables "Not | Write", each text of the last column passes its rule."""
        for line in self.RULES.splitlines():
            match = re.match(r"\| ((?:GRM|VOC)-\d{2}) \|.*\| ([^|]+) \|$", line)
            if match:
                for text in re.findall(r'"([^"]+)"', match.group(2)):
                    self.assertNotIn(match.group(1), rules(text), line)

    def test_brief(self) -> None:
        def make(*argv: str) -> str:
            return brief.brief(brief.build_parser().parse_args(list(argv)))

        self.assertNotIn("ESP-01", make("--type", "readme"))
        for name in brief.TYPES:
            for flags in ([], ["--ledger", "--risk", "--procedure"], ["--review", "--description", "--diagram", "process"]):
                text = make("--type", name, "--language", "es", *flags)
                self.assertIn("## ESP-01", text)
                self.assertLessEqual(len(text) + text.count("\n"), 25_000)
        self.assertIn("## ESP-01", make("--type", *brief.TYPES, "--language", "es", "--ledger", "--causal", "--review"))


if __name__ == "__main__":
    unittest.main()
