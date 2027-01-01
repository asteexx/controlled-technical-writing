"""German: the word forms, the numbers, and the rules DEU-01 and DEU-03."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ctw.languages.base import Language, LintProfile
from ctw.languages.english import LIMITS as ENGLISH_LIMITS
from ctw.languages.english import UI_AFTER as ENGLISH_UI_AFTER
from ctw.languages.english import UI_BEFORE as ENGLISH_UI_BEFORE
from ctw.languages.shared import (
    heading_words,
    normalize_numbers,
    report_forms_of_address,
    report_late_condition,
    report_second_action,
    without_lead_code,
)
from ctw.markdown import sentence_spans

if TYPE_CHECKING:
    from ctw.lint.page import Page

FUNCTION_WORDS = frozenset(
    """der die das den dem des und ist sind ein eine einen einem einer nicht mit für auf von zu zum zur im vom beim
    sich oder wenn sie wird werden wurde kann muss müssen können aus bei nach auch als durch über unter vor wie dass
    nur noch ihre ihren diese dieser dieses diesen jede jeder jeden bis seit aber weil danach""".split()
)
ALSO_ENGLISH = frozenset("in an was will has".split())  # English words that are also German words or frequent in German text
_ENDINGS = ("", "e", "er", "es", "en", "em")
_SEPARABLE = (
    "zusammen", "herunter", "bereit", "zurück", "sicher", "weiter", "hinzu", "durch", "fertig", "hoch", "nach", "fest", "frei",
    "her", "hin", "los", "auf", "aus", "ein", "mit", "vor", "dar", "ab", "an", "zu",
)
_NOT_SEPARABLE = {"analysieren", "abonnieren", "antworten", "einigen"}
_NO_GE = re.compile(r"^(?:be|emp|ent|er|ge|miss|ver|zer|über|unter|wieder)|ieren$")


def split_prefix(verb: str) -> tuple[str, str]:
    """The separable prefix and the rest: "durchführen" gives ("durch", "führen"). Without a prefix: ("", verb)."""
    if verb not in _NOT_SEPARABLE:
        for prefix in _SEPARABLE:
            if verb.startswith(prefix) and len(verb) - len(prefix) >= 5:
                return prefix, verb[len(prefix):]
    return "", verb


def german_verb_forms(infinitive: str) -> set[str]:
    """The forms of a regular German verb that are one word: "durchführt", "durchgeführt", "durchzuführen".

    A separated form ("führen Sie ... durch") needs a pattern in the word list. An irregular form needs the key "forms"."""
    prefix, base = split_prefix(infinitive)
    stem = base[:-2] if base.endswith("en") else base[:-1]
    forms = {infinitive, infinitive + "s", *(prefix + stem + e for e in ("e", "st", "est", "t", "et", "te", "ten", "ete", "eten"))}
    ge = "" if _NO_GE.search(base) else "ge"
    forms |= {prefix + ge + stem + t + e for t in ("t", "et") for e in _ENDINGS}
    forms |= {infinitive + "d" + e for e in _ENDINGS}
    if prefix:
        forms.add(prefix + "zu" + base)
    return forms


def german_noun_forms(noun: str) -> set[str]:
    if noun.endswith("e"):
        return {noun, noun + "n", noun + "s"}
    if noun.endswith("nis"):
        return {noun, noun + "ses", noun + "se", noun + "sen"}
    return {noun + e for e in ("", "s", "es", "e", "en", "n")}


def german_adjective_forms(adjective: str) -> set[str]:
    """Also the comparative and the superlative: "robust" gives "robustere" and "robusteste"."""
    stem = adjective[:-2] + "l" if adjective.endswith("el") else adjective
    forms = {adjective} | {stem + e for e in _ENDINGS[1:]} | {stem + "er" + e for e in _ENDINGS}
    return forms | {base + degree + e for base in (adjective, stem) for degree in ("st", "est") for e in _ENDINGS[1:]}


def inflect_german(term: str, kind: str | None) -> set[str]:
    """The forms of the last word of a term. The other words do not change: "zur Verfügung stellen"."""
    *rest, head = term.split(" ")
    makers = {"verb": german_verb_forms, "noun": german_noun_forms, "adj": german_adjective_forms}
    heads = makers[kind](head) if kind in makers else {head}
    return {" ".join([*rest, form]) for form in heads}


_VERBS = """abonnieren aktivieren aktualisieren analysieren archivieren beachten beantragen bearbeiten beenden beginnen benachrichtigen
    benennen berechnen bestätigen bewegen bitten brechen deaktivieren definieren deinstallieren dokumentieren drehen drucken drücken
    entfernen entpacken ergänzen erhöhen ersetzen erstellen erweitern exportieren fahren folgen formatieren fragen fügen führen füllen
    geben gehen generieren halten hängen holen importieren informieren installieren isolieren kennzeichnen klicken klonen kompilieren
    konfigurieren kontaktieren kontrollieren kopieren laden legen leeren leiten lesen löschen lösen machen markieren melden messen
    migrieren mounten nehmen notieren nutzen öffnen packen passen planen prüfen registrieren reparieren richten rufen schalten schicken
    schieben schließen schreiben senden setzen sichern signieren speichern sperren starten stellen stoppen suchen synchronisieren
    tauschen teilen testen tippen tragen trennen überprüfen übertragen überwachen umbenennen verbinden vergeben vergleichen verknüpfen
    verringern verschieben verschlüsseln verteilen verwenden verwerfen wählen warten wechseln widerrufen wiederherstellen wiederholen
    zählen zeigen ziehen""".split()
_IRREGULAR_DU = {
    "lesen": "lies", "nehmen": "nimm", "geben": "gib", "vergeben": "vergib", "brechen": "brich", "messen": "miss",
    "verwerfen": "verwirf", "sehen": "sieh", "gehen": "geh",
}
INFINITIVES = set(_VERBS) | {"sehen", "lassen"}
DU_IMPERATIVES = {"lass", "halt"} | {
    form for verb in INFINITIVES for form in
    ({_IRREGULAR_DU[verb]} if verb in _IRREGULAR_DU else {verb[:-1]} if verb.endswith("en") else {verb[:-1] + "e", verb[:-3] + "le"})
}
# These forms are also nouns. They are instructions only before an object: "Suche die Datei".
_ALSO_NOUNS = {"folge", "frage", "suche", "lade", "fahre", "halt", "drucke", "liste", "messe"}
# "Können Sie" and "sehen Sie" after a condition are statements: "Wenn der Test fertig ist, sehen Sie das Ergebnis."
_NOT_IMPERATIVE = set(
    """haben hatten hätten sind waren wären werden würden können könnten müssen müssten sollen sollten dürfen dürften möchten mögen
    wollen brauchen benötigen sehen finden erhalten bekommen wissen kennen sparen erreichen erkennen bestimmen""".split()
)
_VERB_SIE = r"(?:\w+(?:en|rn|ln)|[Ss]eien)\s+Sie\b"
_SIE_RE = re.compile(
    rf"(?:(?:bitte|dann|danach|anschließend|zuerst|zunächst|jetzt|nun)\s+)?(?:\w+(?:en|rn|ln)\s+und\s+)?(?={_VERB_SIE})(\w+)", re.IGNORECASE
)
DU_PRONOUN_RE = re.compile(r"(?<![\w-])(?:[Dd]u|[Dd]ich|[Dd]ir|[Dd]eine?[nmrs]?)(?![\w-])")
OBJECT_STARTERS = set(
    """der die das den dem des ein eine einen einem einer dein deine deinen deinem deiner ihr ihre ihren ihrem ihrer dich dir sich
    alle jede jeden jedes diese diesen dieses dieser beide auf in im mit zu zum zur nach von vom aus bis x""".split()
)
CONDITION_STARTERS = re.compile(
    r"^(wenn|falls|sobald|sofern|nachdem|bevor|ehe|solange|während|um|für|in|im|auf|mit|nach|vor|bei|beim|zum|zur|ab|seit|unter"
    r"|über|von|vom|aus|ohne|durch|an|am|bis|sollte|sollten)\b",
    re.IGNORECASE,
)
# "Nur, wenn" and "auch wenn" do not give the condition of the command.
LATE_CONDITION = re.compile(r"(?<!\bnur)(?<!\bdann)(?<!\bauch),\s+(wenn|falls|sobald|sofern|nachdem|bevor|ehe)\s", re.IGNORECASE)
_SECOND_SIE_RE = re.compile(rf"(?:,|\bund)\s+(?:dann\s+|danach\s+|anschließend\s+)?(?={_VERB_SIE})(\w+)")
_SECOND_VERB_RE = re.compile(
    r"\bund\s+(?:dann\s+|danach\s+|anschließend\s+)?([a-zäöüß]+)\s+(?:der|die|das|den|dem|eine?[nmr]?|[Ii]hre?[nmr]?|deine?[nmr]?|X)\b"
)


def german_command(sentence: str) -> tuple[str, bool]:
    """The command without its leading condition. The command starts at the verb before "Sie": "Wenn A, der B, fehlt, starten Sie C"."""
    text = sentence.strip()
    if not CONDITION_STARTERS.match(text):
        return text, False
    command = re.search(rf",\s+(?:so\s+|dann\s+)?(?={_VERB_SIE})", text)
    if command:
        return text[command.end():], True
    stripped = False
    while CONDITION_STARTERS.match(text) and "," in text[:150]:
        text = text[text.index(",") + 1 :].strip()
        stripped = True
    return text, stripped


def is_german_infinitive(word: str) -> bool:
    """True for a known verb, also with a separable prefix: "starten", "herunterladen". A noun starts with a capital letter."""
    return word in INFINITIVES or split_prefix(word)[1] in INFINITIVES


def german_address(sentence: str) -> str | None:
    """The form of an instruction: "Sie" ("Öffnen Sie die Datei"), "du" ("Öffne die Datei"), "infinitive" ("Datei öffnen"), or None."""
    text, _ = german_command(sentence)
    polite = _SIE_RE.match(text)
    if polite:
        return None if polite.group(1).lower() in _NOT_IMPERATIVE or text.rstrip().endswith("?") else "Sie"
    words = [word.strip(".,:;!?\"'*()„“»«") for word in text.split()]
    words = [word for word in words if word and word.lower() != "bitte"]
    if not words or re.search(r"\bSie\b", text):
        return None
    first = words[0].lower()
    if first in DU_IMPERATIVES and (first not in _ALSO_NOUNS or (len(words) > 1 and words[1].lower() in OBJECT_STARTERS)):
        return "du"
    if is_german_infinitive(words[-1]) or (is_german_infinitive(first) and len(words) > 1):
        return "infinitive"
    return None


def has_second_action(command: str, address: str | None) -> bool:
    """SEN-02: "Öffnen Sie die Datei und speichern Sie die Kopie", "Stoppen und entfernen Sie den Container"."""
    if address == "Sie":
        if re.match(rf"\w+(?:en|rn|ln)\s+und\s+{_VERB_SIE}", command):
            return True
        if any(match.group(1).lower() not in _NOT_IMPERATIVE for match in _SECOND_SIE_RE.finditer(command)):
            return True
        return any(is_german_infinitive(match.group(1)) for match in _SECOND_VERB_RE.finditer(command))
    if address == "du":
        return any(match.group(1) in DU_IMPERATIVES for match in _SECOND_VERB_RE.finditer(command))
    if address == "infinitive":
        parts = [part.split() for part in re.split(r"\s+und\s+", command.rstrip(" .:"))]
        return len(parts) > 1 and all(part and is_german_infinitive(part[-1]) for part in parts[-2:])
    return False

SMALL_WORDS = frozenset(
    """ab als am an auf aus bei beim bis das dem den der des die durch ein eine einem einen einer für gegen im in ist mit nach oder
    ohne seit über um und unter vom von vor wie zu zum zur""".split()
)
UI_BEFORE = re.compile(
    r"(?:\b(?:auf|in|im|unter|von|vom|aus|bei|zu|zur|zum|Sie|und|oder|der|die|das|den|dem|dann|namens|Schaltfläche|Registerkarte|"
    r"Menü|Menüpunkt|Feld|Option|Seite|Dialogfeld|Dialog|Fenster|Link|Symbol|Liste|Abschnitt|Spalte|Kontrollkästchen|Taste|Bereich|"
    r"Einstellung|klicke|wähle|drücke|öffne|aktiviere|deaktiviere|tippe)|>|,)\s*$",
    re.IGNORECASE,
)
UI_AFTER = re.compile(
    r"^-?\s*(?:Schaltfläche|Registerkarte|Menü|Feld|Option|Seite|Dialogfeld|Fenster|Link|Symbol|Liste|Spalte|Taste|Button|aus\b|ein\b)"
)
TERMS_HEADING = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:begriffe|glossar|abkürzungen|definitionen|terminologie)\b", re.IGNORECASE)
ANSWER_HEADING = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s+)?(?:antwort|zusammenfassung|kurzfassung|eckdaten|das\s+wichtigste|ergebnis|ergebnisse|befunde|fazit)\b",
    re.IGNORECASE,
)
_MONTH = r"(?:Jan|Jän|Feb|Mär|Apr|Mai|Jun|Jul|Aug|Sep|Okt|Nov|Dez)[a-zä]*"
# The period of an abbreviation or of an ordinal number does not end a sentence: "z. B.", "am 12. November".
_INNER_PERIOD_RE = re.compile(
    r"(?<![\w.])(?:z\.\s?B|d\.\s?h|u\.\s?a|v\.\s?a|i\.\s?d\.\s?R|o\.\s?g|s\.\s?[ou]|bzw|ggf|evtl|inkl|exkl|zzgl|ca|vgl|bspw|sog)"
    r"\.(?=\s+\S)"
    r"|(?<![\w.])(?:Nr|max|min|mind|Abs|Art|Kap)\.(?=\s+\d)"
    r"|(?<![\w.])(?:usw|etc|o\.\s?ä|u\.\s?ä)\.(?=\s+[a-zäöüß])"
    rf"|(?<![\w.,])\d{{1,2}}\.(?=\s+(?:[a-zäöüß]|{_MONTH}\b|Quartal\b|Jahrhundert\b|Mal\b))"
)


def mask_periods(text: str) -> str:
    """Replace the periods inside a sentence with spaces. The length of the text does not change."""
    return _INNER_PERIOD_RE.sub(lambda match: match.group(0).replace(".", " "), text)


def normalize_german(text: str) -> str:
    """German text in the form of the fact check. The number of lines does not change.

    Numbers: "1.800", "1 800", and "1'800" give "1800", and "99,9 %" gives "99.9 %". Times: "14.30 Uhr" and "14 Uhr" give
    "14:30 Uhr" and "14:00 Uhr". Compounds: "API-Schlüssel" gives "API Schlüssel", because the source can have "API key"."""
    text = re.sub(r"(?<![\d:.,])([01]?\d|2[0-3])\.([0-5]\d)(?=\s+Uhr\b)", r"\1:\2", text)
    text = re.sub(r"(?<![\d:.,])([01]?\d|2[0-3])(?=\s+Uhr\b)", r"\1:00", text)
    text = re.sub(r"(?<![\w.,'’])(\d{1,3})((?:['’]\d{3})+)(?!\d)", lambda m: m.group(1) + re.sub(r"\D", "", m.group(2)), text)
    text = re.sub(r"(?<=[A-Za-z0-9])-(?=[A-ZÄÖÜ][a-zäöüß])", " ", text)
    return mask_periods(normalize_numbers(text))


def has_title_case(text: str) -> bool:
    """All nouns have a capital letter. A capital article or preposition in the heading shows title case."""
    return any(
        word[:1].isupper() and not word.isupper() and word.lower() in SMALL_WORDS
        for word in re.findall(r"(?<=[^\W\d_]\s)[^\W\d_]+", heading_words(text))
    )


def is_instruction(sentence: str) -> bool:
    """"Datei öffnen" can be a heading, and "Starte" can be the first person. Only the form with "Sie" shows an instruction."""
    return german_address(sentence) == "Sie"


def check_instruction(page: Page, sentence: str, start: int, end: int) -> None:
    """SEN-02 and PRO-02 for a German instruction."""
    command, has_condition = german_command(sentence)
    address = german_address(command)
    if address is None:
        return  # A statement in a numbered list
    if has_second_action(command, address):
        report_second_action(page, start, end)
    late = None if has_condition else LATE_CONDITION.search(sentence)
    if late:
        report_late_condition(page, start, end, late.group(1))


def check_document(page: Page) -> None:
    """DEU-01: one form of address. DEU-03: separators in numbers. The word lists check DEU-02."""
    found: dict[str, list[tuple[int, int]]] = {}
    for block in page.blocks:
        if block.kind not in ("paragraph", "item"):
            continue
        for index, (start, end) in enumerate(sentence_spans(page.doc, block)):
            address = german_address(without_lead_code(page.doc.length[start:end]))
            if address == "Sie" or (address and block.ordered and index == 0):
                found.setdefault(address, []).append((start, end))
            elif DU_PRONOUN_RE.search(page.doc.words[start:end]):
                found.setdefault("du", []).append((start, end))
    report_forms_of_address(
        page, "DEU-01", found, "Use one form in the full document. Default: the imperative with \"Sie\" (\"Öffnen Sie\").",
    )
    text = page.doc.words
    for match in re.finditer(r"(?<![\w.,-])[1-9]\d{0,2}(?:,\d{3})+(?![\w]|[.,]\d)", text):
        page.add(
            "warning", "DEU-03", match.start(), match.end(), "Comma before three digits",
            "In German, the comma is the decimal sign. Write a space for the thousands: \"30 000\". If it is a decimal number, keep it.",
        )
    unit = r"\s?(?:%|(?:Prozent|[KMGT]i?B|[KMG]?Hz|ms|s|min|h|mm|cm|m|km|kg|g|Euro|EUR|Sekunden|Minuten|Stunden|Tage|Mal)\b|°C|€)"
    for match in re.finditer(rf"(?<![\w.,-])\d+\.(?:\d{{1,2}}|\d{{4,}}|(?<=\b0\.)\d{{3}})(?={unit})", text):
        page.add(
            "warning", "DEU-03", match.start(), match.end(), "Point as the decimal sign",
            "Write a comma: \"99,9 %\". For readers in Switzerland, the point is correct.",
        )
    points = list(re.finditer(r"(?<![\w.,-])(?<!Version )[1-9]\d{0,2}(?:\.\d{3})+(?![\w]|\.\d)", text))
    spaces = list(re.finditer("(?<![\\w.,-])[1-9]\\d{0,2}(?:[ \u00a0\u202f]\\d{3})+(?![\\w]|[.]\\d)", text))
    if points and spaces:
        fewer, more = sorted((points, spaces), key=len)
        page.add(
            "warning", "DEU-03", fewer[0].start(), fewer[0].end(),
            f"Two separators of thousands: \"{more[0].group(0)}\" and \"{fewer[0].group(0)}\"",
            "Use one separator in the full document. Default: a space.",
        )


# An item is a noun with an optional article and adjective. A comma also separates clauses.
_ITEM = r"(?:(?:der|die|das|den|dem|eine?[nmr]?|[a-zäöüß]+e[nmrs]?)\s+){0,2}[A-ZÄÖÜ][\w-]+"

GERMAN = Language(
    code="de",
    name="German",
    function_words=FUNCTION_WORDS,
    also_english=ALSO_ENGLISH,
    lint=LintProfile(
        # On 15 pages of the Kubernetes documentation, the mean sentence has 14.9 words in German
        # and 15.0 in English, and 9 % and 11 % of the sentences have more than 25 words.
        limits=ENGLISH_LIMITS,
        lexicon_folder="de/",
        spelling_variants=False,
        inflect=inflect_german,
        signal_words=frozenset({"GEFAHR", "WARNUNG", "VORSICHT", "ACHTUNG", "HINWEIS", "WICHTIG", "TIPP"}),
        risk_words="GEFAHR|WARNUNG|VORSICHT|ACHTUNG",
        note_words="HINWEIS|Hinweis",
        faq_words=r"häufig(?:e|\s+gestellte)\s+fragen",
        terms_heading=TERMS_HEADING,
        answer_heading=ANSWER_HEADING,
        note_requirement=re.compile(r"\b(muss|müssen|musst|darf nicht|dürfen nicht)\b"),
        # "Dienstgütevereinbarung (SLA, englisch für ...)", "SLA (Service-Level-Agreement)", "SLA steht für ..."
        definitions=re.compile(
            r"\(([A-ZÄÖÜ][\w&-]*[A-ZÄÖÜ0-9]),|(?<![\w&-])([A-ZÄÖÜ][A-ZÄÖÜ0-9&]*[A-ZÄÖÜ0-9])\s+"
            r"(?:bedeutet|steht für|ist die Abkürzung|\((?=[A-ZÄÖÜ]?[a-zäöüß]))"
        ),
        capitals="A-ZÄÖÜ",
        # An abbreviation is often the first part of a compound: "SLO-Wert".
        after_abbreviation=r"(?![\w&]|-(?![A-ZÄÖÜ][a-zäöüß]))",
        enumeration=re.compile(rf"(?:\b{_ITEM},\s+){{2,}}{_ITEM}\s+(?:und|oder|sowie)\s+{_ITEM}"),
        list_item_end=re.compile(r"(,|;|\bund|\boder)$"),
        list_item_end_message="List item ends with a comma, a semicolon, or a conjunction",
        ui_before=(UI_BEFORE, ENGLISH_UI_BEFORE),
        ui_after=(UI_AFTER, ENGLISH_UI_AFTER),
        sentence_dash=re.compile(r"(?<=[^\s|])\s–\s(?=[^\s|])"),  # "10–20" is a range.
        closing_quote_after=("„", "“"),
        quotation_advice="Use „ “ or straight quotation marks.",
        mask_length=mask_periods,
        is_title_case=has_title_case,
        is_instruction=is_instruction,
        check_instruction=check_instruction,
        check_document=check_document,
    ),
)
