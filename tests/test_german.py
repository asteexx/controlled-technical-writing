"""Tests for German documents: language detection, word forms, linter, fact check, consistency check, and brief.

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
from ctw.config import DEFAULT_CONFIG  # noqa: E402
from ctw.facts.compare import check as compare_texts  # noqa: E402
from ctw.facts.text import Text  # noqa: E402
from ctw.facts.tokens import extract_tokens  # noqa: E402
from ctw.languages import by_code, detect_language  # noqa: E402
from ctw.languages.german import (  # noqa: E402
    german_address,
    german_adjective_forms,
    german_noun_forms,
    german_verb_forms,
    mask_periods,
    normalize_german,
    stem_german,
)
from ctw.lint.engine import Linter  # noqa: E402
from ctw.lint.lexicon import Lexicon  # noqa: E402
from ctw.lint.report import Finding as LintFinding  # noqa: E402
from ctw.markdown import Document  # noqa: E402

SAMPLES = Path(__file__).resolve().parent / "samples"


def lint(text: str, **config) -> list[LintFinding]:
    merged = {**DEFAULT_CONFIG, "language": "de", **config}
    return Linter(Lexicon(merged), merged, config.get("mode") or "standard").run(Path("t.md"), text)


def rules(text: str, **config) -> set[str]:
    return {finding.rule for finding in lint(text, **config)}


def run(module, *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        code = module.main(list(argv))
    return code, out.getvalue()


def steps(*lines: str) -> str:
    return "Liste:\n\n" + "".join(f"{number}. {line}\n" for number, line in enumerate(lines, 1))


class DetectionTest(unittest.TestCase):
    def test_samples(self) -> None:
        for name, language in (("de-clean.md", "de"), ("de-slop.md", "de"), ("clean.md", "en"), ("es-clean.md", "es")):
            self.assertEqual(language, detect_language((SAMPLES / name).read_text(encoding="utf-8")), name)

    def test_english_words_in_a_german_text(self) -> None:
        text = "Der Pod läuft in einem Cluster. In der API ist ein Fehler, was in den Logs steht. Prüfen Sie in der Konsole die Pods."
        self.assertEqual("de", detect_language(text))
        self.assertEqual("en", detect_language("When the pods die, the controller starts new pods in the cluster. Do not stop it."))

    def test_marker_and_option(self) -> None:
        self.assertEqual("de", detect_language("<!-- ctw-language: de -->\nText."))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.md"
            path.write_text("Text.\n", encoding="utf-8")
            report = json.loads(run(lint_text, str(path), "--format", "json", "--language", "de")[1])
            self.assertEqual(["de"], list(report["languages"].values()))
            self.assertIn("1 in German", run(lint_text, str(path), "--language", "de")[1])


class WordFormTest(unittest.TestCase):
    def test_verbs(self) -> None:
        for verb, forms in {
            "durchführen": ("durchführt", "durchgeführt", "durchgeführte", "durchzuführen", "durchführte"),
            "modifizieren": ("modifiziert", "modifizierten", "modifiziere"),
            "gewährleisten": ("gewährleistet", "gewährleistete"),
        }.items():
            for form in forms:
                self.assertIn(form, german_verb_forms(verb))
        self.assertNotIn("gemodifiziert", german_verb_forms("modifizieren"))

    def test_nouns_and_adjectives(self) -> None:
        self.assertIn("zielsetzungen", german_noun_forms("zielsetzung"))
        self.assertLessEqual({"robust", "robuste", "robustem", "robustere", "robusteste"}, german_adjective_forms("robust"))
        self.assertIn("flexible", german_adjective_forms("flexibel"))

    def test_address(self) -> None:
        for text, address in (
            ("Öffnen Sie die Datei.", "Sie"),
            ("Bitte öffnen Sie die Datei.", "Sie"),
            ("Wenn der Dienst, der die Daten liest, ausfällt, starten Sie ihn neu.", "Sie"),
            ("Öffne die Datei.", "du"),
            ("Lies das Protokoll.", "du"),
            ("Speichere die Datei.", "du"),
            ("Datei öffnen", "infinitive"),
            ("Den Dienst neu starten.", "infinitive"),
            ("Das Paket herunterladen.", "infinitive"),
            ("Die API liefert Daten.", None),
            ("Liste der Dienste", None),
            ("Suche nicht möglich", None),
            ("Können Sie die Datei öffnen?", None),
            ("Wenn der Test fertig ist, sehen Sie das Ergebnis.", None),
        ):
            self.assertEqual(address, german_address(text), text)

    def test_correct_words_that_look_like_a_reported_word(self) -> None:
        """These correct texts gave false findings on real documentation."""
        for text in (
            "Der Dienst erlaubt list, update und patch.",
            "Die Datei ca.crt gehört zum Zertifikat.",
            "Der Ordner ist /Users/team.",
            "Die Standard-E-Mail-Adresse ist gültig.",
            "Die Erfolge stehen im Bericht.",
            "Setzen Sie einfache Anführungszeichen.",
            "Lesen Sie die Pods, die mit den laufenden Jobs verbunden sind.",
            "Prüfen Sie die Datei, die im Ordner ist.",
            "Der Dienst läuft weiter, während auf die Antwort gewartet wird.",
            "Das Kubelet stellt\nsicher, dass der Pod läuft.",
            "Die aktuelle Version ist 2.",
            "Die Zahlen stehen im folgenden Abschnitt.",
        ):
            self.assertEqual([], [f"{f.rule} {f.match}" for f in lint(text)], text)


class LinterTest(unittest.TestCase):
    def test_samples(self) -> None:
        self.assertEqual([], lint((SAMPLES / "de-clean.md").read_text(encoding="utf-8")))
        found = rules((SAMPLES / "de-slop.md").read_text(encoding="utf-8"))
        expected = {"DEU-01", "DEU-02", "DEU-03", "GRM-03", "GRM-04", "GRM-05", "GRM-06", "GRM-08", "GRM-10", "GRM-11", "PRO-01", "PRO-02",
                    "PUN-01", "SEN-02", "SLP-01", "SLP-02", "SLP-03", "SLP-06", "SLP-08", "SLP-10", "SLP-11", "SLP-14", "SLP-15",
                    "SLP-16", "SLP-17", "SLP-19", "SLP-20", "VOC-01", "VOC-02", "VOC-08", "VOC-12", "VOC-13"}
        self.assertEqual(set(), expected - found)

    def test_pairs(self) -> None:
        pairs = [
            ("GRM-03", "Das Token ist alle 90 Tage zu erneuern.", "Erneuern Sie das Token alle 90 Tage."),
            ("GRM-04", "Die Anfrage wird vom Server geprüft.", "Die Anfrage wird stündlich geprüft."),
            ("GRM-04", "Das ist die Datei, die vom Server gelesen wird.", "Das ist die Datei, die der Server liest."),
            ("GRM-05", "Die vom Server an den Client gesendete Anfrage fehlt.", "Die Anfrage, die der Server an den Client sendet, fehlt."),
            ("GRM-06", "Der Dienst stellt eine API zur Verfügung.", "Der Dienst hat eine API."),
            ("GRM-08", "Das Team sollte den Port ändern.", "Das Team muss den Port ändern."),
            ("GRM-10", "Stellen Sie sicher, das der Port offen ist.", "Stellen Sie sicher, dass der Port offen ist."),
            ("GRM-11", "Der oben genannte Dienst startet.", "Der Importdienst startet."),
            ("VOC-01", "Führen Sie ein Update des Servers durch.", "Aktualisieren Sie den Server."),
            ("VOC-02", "Die Auslastung liegt bei über 80 %.", "Die Auslastung ist mehr als 80 %."),
            ("VOC-02", "Der Dienst stoppt, da die Datei fehlt.", "Der Dienst stoppt, weil die Datei fehlt."),
            ("VOC-08", "Das Team deployt den Dienst.", "Das Team stellt den Dienst bereit."),
            ("VOC-09", "Die API's sind stabil.", "Die APIs sind stabil."),
            ("VOC-10", "Der XYZ-Wert ist fest.", "Das Lieferziel (XYZ, englische Abkürzung) ist fest. Der XYZ-Wert bleibt gleich."),
            ("VOC-12", "Die Benutzer:innen lesen die Anleitung.", "Das Team liest die Anleitung."),
            ("VOC-13", "Verwenden Sie einen Client, z. B. den offiziellen.", "Verwenden Sie einen Client, zum Beispiel den offiziellen."),
            ("VOC-14", "Das Projekt startet in 2026.", "Das Projekt startet im Jahr 2026."),
            ("PUN-03", "Kopieren Sie die Datei(en).", "Kopieren Sie die Dateien."),
            ("SLP-10", "Der Dienst speichert alles, was die Arbeit erleichtert.", "Der Dienst speichert alles."),
            ("SLP-11", "Der Dienst stoppt – die Daten bleiben.", "Der Dienst braucht 10–20 Sekunden."),
            ("SLP-19", "# Leitfaden Für Die Sicherung", "# Installation von Server und Datenbank"),
            ("DEU-02", "Der API Schlüssel ist gültig.", "Der API-Schlüssel ist gültig."),
            ("DEU-02", "Die Datenbankverbindungszeitüberschreitung ist kurz.", "Die Zeitüberschreitung der Datenbankverbindung ist kurz."),
            ("DEU-02", "Das Container-Registry-Zugriffs-Token fehlt.", "Das Token für die Container-Registry fehlt."),
            ("DEU-03", "Es gibt 12,000 Zeilen.", "Es gibt 12 000 Zeilen."),
            ("DEU-03", "Der Wert ist 99.9 %.", "Der Wert ist 99,9 %."),
            ("DEU-03", "Es gibt 12.000 Zeilen und 30 000 Dateien.", "Es gibt 12.000 Zeilen und 30.000 Dateien."),
            ("LST-01", "Das System hat die API, die Warteschlange, die Datenbank und das Dashboard.",
             "Das System hat die API, die Warteschlange und die Datenbank."),
        ]
        for rule, bad, good in pairs:
            with self.subTest(rule=rule, bad=bad):
                self.assertIn(rule, rules(bad))
                self.assertNotIn(rule, rules(good))

    def test_steps(self) -> None:
        for step in ("Öffnen Sie die Datei und speichern Sie die Kopie.", "Bitte öffnen Sie die Datei und speichern Sie die Kopie.",
                     "Stoppen und entfernen Sie den Container.", "Öffne die Datei und speichere die Kopie.", "Datei öffnen und Kopie speichern"):
            self.assertIn("SEN-02", rules(steps(step, "Datei schließen")), step)
        self.assertIn("PRO-02", rules(steps("Starten Sie den Dienst neu, wenn der Test fehlschlägt.", "Schließen Sie die Datei.")))
        good = rules(steps("Wenn der Test fehlschlägt, starten Sie den Dienst neu.", "Prüfen Sie, ob der Port offen ist.",
                           "Öffnen Sie die Dateien config.yaml und app.yaml."))
        self.assertFalse(good & {"SEN-02", "PRO-02"})

    def test_one_form_of_address(self) -> None:
        for pair in (("Öffnen Sie die Datei.", "Schließen Sie die Datei."), ("Öffne die Datei.", "Schließe die Datei."), ("Datei öffnen", "Datei schließen")):
            self.assertNotIn("DEU-01", rules(steps(*pair)))
        self.assertIn("DEU-01", rules(steps("Öffnen Sie die Datei.", "Datei schließen")))
        self.assertIn("DEU-01", rules("Öffnen Sie die Datei. Danach kannst du den Dienst starten."))

    def test_sentence_limits_are_the_english_limits(self) -> None:
        def text(count: int) -> str:
            return " ".join(["Wert"] * count) + ".\n"

        self.assertEqual(by_code("en").lint.limits["standard"], by_code("de").lint.limits["standard"])
        self.assertNotIn("SEN-01", rules(text(30)))
        self.assertIn("SEN-01", rules(text(31)))
        self.assertIn("SEN-01", rules(text(26), profile="strict"))
        self.assertIn("SEN-01", rules("Öffnen Sie " + text(24)))

    def test_period_of_a_date_or_an_abbreviation_does_not_end_a_sentence(self) -> None:
        """Without this, a long sentence with a date counts as two short sentences."""
        text = "Am 12. November 2026 " + " ".join(["Wert"] * 27) + ".\n"
        self.assertIn("SEN-01", rules(text))
        self.assertEqual(len(text), len(mask_periods(text)))
        self.assertEqual("Der Wert ist 12. Der Dienst läuft.", mask_periods("Der Wert ist 12. Der Dienst läuft."))

    def test_specification_mode(self) -> None:
        self.assertIn("TXT-03", rules("Der Client MUSS das Token senden."))
        self.assertNotIn("TXT-03", rules("Der Client MUSS das Token senden.", mode="specification"))
        self.assertIn("TXT-03", rules("Der Client kann das Token senden.", mode="specification"))

    def test_notes_and_notices(self) -> None:
        self.assertIn("PRO-05", rules("HINWEIS: Starten Sie den Dienst neu."))
        self.assertNotIn("PRO-05", rules("HINWEIS: Der Neustart dauert 2 Minuten."))
        self.assertIn("SEN-01", rules("WARNUNG: " + " ".join(["Wert"] * 26) + ".\n"))

    def test_lists_of_other_languages_do_not_apply(self) -> None:
        self.assertEqual(set(), rules("Der Plan heißt seamless."))
        self.assertFalse({"ESP-01", "ESP-02", "ESP-03"} & rules("Warum? Es gibt 30.000 Zeilen."))

    def test_quotations_are_not_checked(self) -> None:
        for text in ("Die Meldung ist „Es ist wichtig zu beachten, dass X“.", "Die Meldung ist »Zögern Sie nicht« und »Bitte warten«.",
                     'Die Meldung ist "Zögern Sie nicht".'):
            self.assertEqual(set(), rules(text), text)
        # The text between two quotations is not a quotation, with «A» and with »A«.
        self.assertIn("SLP-04", rules("Die Werte «A» sind sehr «B»."))
        self.assertIn("SLP-04", rules("Die Werte »A« sind sehr »B«."))


class FactTest(unittest.TestCase):
    ENGLISH = ("The outage was on November 12, 2026. 18% of the requests failed. The queue had 6,400 messages. The restore takes 45 minutes. "
               "The limit is 99.9%. The load was 1,800,000 rows. The API key changes every three days. The agent retries three times. "
               "It started at 14:30 UTC. Use AES-256 encryption.")
    GERMAN = ("Der Ausfall war am 12. November 2026. 18 % der Anfragen schlugen fehl. Die Warteschlange hatte 6400 Nachrichten. "
              "Die Wiederherstellung dauert 45 Minuten. Der Grenzwert ist 99,9 %. Die Last war 1.800.000 Zeilen. Der API-Schlüssel ändert sich "
              "alle drei Tage. Der Agent versucht es dreimal. Der Ausfall begann um 14.30 Uhr (UTC). Verwenden Sie die AES-256-Verschlüsselung.")

    def test_same_values_in_two_languages(self) -> None:
        self.assertEqual([], compare_texts([("en", self.ENGLISH)], ("de", self.GERMAN)))

    def test_changed_values(self) -> None:
        for old, new in (("6400", "6 500"), ("12. November", "13. November"), ("dreimal", "viermal"), ("drei Tage", "vier Tage"), ("14.30", "15.30")):
            self.assertIn(old, self.GERMAN)
            found = compare_texts([("en", self.ENGLISH)], ("de", self.GERMAN.replace(old, new)))
            self.assertEqual({"invented", "lost"}, {f.check for f in found}, new)

    def test_numeric_date(self) -> None:
        self.assertEqual([], compare_texts([("en", self.ENGLISH)], ("de", self.GERMAN.replace("12. November 2026", "12.11.2026"))))

    def test_normal_form(self) -> None:
        for text, expected in (("1.800", "1800"), ("30'000", "30000"), ("30\u00a0000", "30000"), ("99,9 %", "99.9 %"), ("192.168.100.100", "192.168.100.100"),
                               ("14 Uhr", "14:00 Uhr"), ("VPN-Verbindung", "VPN Verbindung"), ("v1.200.300", "v1.200.300")):
            self.assertEqual(expected, normalize_german(text), text)
        self.assertEqual("`1.800` 1800", by_code("de").facts.normalize_prose("`1.800` 1.800"))

    def test_english_text_has_no_german_units(self) -> None:
        text = Text("Add one tag to the image.", "en")
        self.assertEqual([], [token for token in extract_tokens(text, None) if token.kind == "number"])

    def test_statements_in_one_language(self) -> None:
        output = "Das Team ändert das Passwort des Administrators jeden Monat."
        self.assertIn("unsupported", {f.check for f in compare_texts([("a", self.GERMAN)], ("b", output))})
        self.assertEqual([], compare_texts([("a", self.GERMAN)], ("b", self.GERMAN)))

    def test_stems(self) -> None:
        for forms in (("gelöschte", "löschen", "löscht"), ("gespeichert", "speichern"), ("Ausfälle", "Ausfall"), ("Datenbanken", "Datenbank")):
            self.assertEqual(1, len({stem_german(form) for form in forms}), forms)
        self.assertNotEqual(stem_german("Datenbank"), stem_german("Datenbasis"))

    def test_report_names_the_language(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder) / "en.md", Path(folder) / "de.md"
            source.write_text(self.ENGLISH, encoding="utf-8")
            output.write_text(self.GERMAN, encoding="utf-8")
            _, text = run(check, str(output), "--source", str(source), "--max-growth", "15")
            self.assertIn("Language: German.", text)
            self.assertIn("Not run: sentences and length (the sources have another language)", text)


class ConsistencyTest(unittest.TestCase):
    def found(self, text: str) -> list[str]:
        return [f.check for f in check_consistency.check_counts("t", Document(text), "de")]

    def test_counts(self) -> None:
        self.assertEqual(["CON-01"], self.found("Das System hat drei neue Dienste:\n\n- API\n- Warteschlange\n"))
        self.assertEqual([], self.found("Das System hat zwei neue Dienste:\n\n- API\n- Warteschlange\n"))
        self.assertEqual(["CON-01"], self.found("Das System besteht aus drei Diensten:\n\n- API\n- Warteschlange\n"))
        self.assertEqual([], self.found("Von den 20 Berichten haben diese einen Fehler:\n\n- A\n- B\n"))
        self.assertEqual([], self.found("Warten Sie 10 Minuten und prüfen Sie diese Werte:\n\n- A\n- B\n"))

    def test_version_is_not_a_label(self) -> None:
        files = [(name, Document(f"In Version {number} ist die API neu.")) for name, number in (("a", 2), ("b", 3))]
        self.assertEqual([], check_consistency.check_values(files))


class SkillTextTest(unittest.TestCase):
    RULES = (SKILL_DIR / "references" / "de" / "rules.md").read_text(encoding="utf-8")

    def test_rules_have_no_errors(self) -> None:
        found = lint(self.RULES, language="en")
        self.assertEqual([], [f"{f.line}: {f.rule} {f.match}" for f in found if f.severity == "error"])

    def test_limits_in_the_text(self) -> None:
        standard, strict = by_code("de").lint.limits["standard"], by_code("de").lint.limits["strict"]
        self.assertIn(f"{standard[0]} and {standard[1]} words, and {strict[0]} and {strict[1]} words in the strict profile", self.RULES)
        for name in ("SKILL.md", "README.md"):
            self.assertIn("German has the English limits", (SKILL_DIR / name).read_text(encoding="utf-8"), name)

    def test_examples_of_the_tables(self) -> None:
        """In the tables "Not | Write", a text of the column "Not" breaks its rule, and each text of the last column passes it."""
        rows = 0
        for line in self.RULES.splitlines():
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if not re.fullmatch(r"(?:GRM|VOC|SEN)-\d{2}", cells[0]):
                continue
            rows += 1
            bad, good = (re.findall(r'"([^"]+)"', cell) for cell in cells[-2:])
            self.assertTrue(any(cells[0] in rules(text) for text in bad), line)
            for text in good:
                self.assertNotIn(cells[0], rules(text), line)
        self.assertEqual(16, rows)

    def test_example_of_the_rules(self) -> None:
        bad, good = re.search(r'- Not: "(Es ist.+)"\n- Write: "(.+)"', self.RULES).groups()
        self.assertTrue(rules(bad))
        self.assertEqual(set(), rules(good))

    def test_brief(self) -> None:
        def make(*argv: str) -> str:
            return brief.brief(brief.build_parser().parse_args(list(argv)))

        self.assertNotIn("DEU-01", make("--type", "readme", "--language", "es"))
        for name in brief.TYPES:
            for flags in ([], ["--ledger", "--risk", "--procedure"], ["--review", "--description", "--diagram", "process"]):
                text = make("--type", name, "--language", "de", *flags)
                self.assertIn("## DEU-01", text)
                self.assertLessEqual(len(text) + text.count("\n"), 25_000)


if __name__ == "__main__":
    unittest.main()
