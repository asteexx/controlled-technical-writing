#!/usr/bin/env python3
"""Language data of the checks: language detection, Spanish and German word forms, and the rules that depend on the language.

This is a module, not a command. lint_text.py, check_facts.py, and check_consistency.py import it.
The English data is in these scripts. This module gives the Spanish and German data and the functions for all languages.
The word lists are in lexicons/ (English), lexicons/es/ (Spanish), and lexicons/de/ (German).
Only the Python standard library is necessary.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ctw.markdown import fences  # noqa: E402

LANGUAGES = ("en", "es", "de")
LANGUAGE_NAMES = {"en": "English", "es": "Spanish", "de": "German"}
LANGUAGE_MARKER_RE = re.compile(r"<!--\s*ctw-language:\s*(en|es|de)\s*-->")
MIN_HITS = 3  # Function words. A shorter text counts as English, the default.

# Frequent function words that exist in only one of the languages.
_SPANISH_WORDS = set(
    """el la los las del que una unas unos con por para se es está están son y en al como su sus si cuando lo le
    este esta estos estas cada más pero o sin sobre entre desde hasta después antes también según ya debe puede
    haga clic""".split()
)
_ENGLISH_WORDS = set(
    """the of and to is are in for with that this these on be it as at by from an or not if when can must you your
    which will has have was were each more but after before use""".split()
)
_GERMAN_WORDS = set(
    """der die das den dem des und ist sind ein eine einen einem einer nicht mit für auf von zu zum zur im vom beim
    sich oder wenn sie wird werden wurde kann muss müssen können aus bei nach auch als durch über unter vor wie dass
    nur noch ihre ihren diese dieser dieses diesen jede jeder jeden bis seit aber weil danach""".split()
)
_ALSO_GERMAN = set("in an was will has".split())  # English words that are also German words or frequent in German text


def strip_accents(text: str) -> str:
    """Remove the accents of vowels and keep the letter ñ."""
    marked = text.replace("ñ", "\0").replace("Ñ", "\1")
    plain = "".join(c for c in unicodedata.normalize("NFD", marked) if not unicodedata.combining(c))
    return plain.replace("\0", "ñ").replace("\1", "Ñ")


def _without_code(text: str) -> str:
    lines = text.split("\n")
    for fence in reversed(fences(lines)):
        if fence.last is not None:
            lines[fence.first : fence.last + 1] = [" "]
    return re.sub(r"`[^`\n]*`", " ", "\n".join(lines))


def language_marker(text: str) -> str | None:
    """The language of the marker <!-- ctw-language: es -->. A marker in code is not a marker."""
    marker = LANGUAGE_MARKER_RE.search(_without_code(text))
    return marker.group(1) if marker else None


def detect_language(text: str) -> str:
    """"es" or "de" if the function words of the text are mostly Spanish or German, else "en". Code and URLs do not count.

    A marker <!-- ctw-language: es --> decides first."""
    marker = language_marker(text)
    if marker:
        return marker
    prose = re.sub(r"\b[a-zA-Z][\w+.-]*://\S+|<!--.*?-->", " ", _without_code(text), flags=re.S)
    words = [word.lower() for word in re.findall(r"[^\W\d_]+", prose)]

    def count(known: set[str]) -> int:
        return sum(word in known for word in words)

    scores = {"es": (count(_SPANISH_WORDS), count(_ENGLISH_WORDS)), "de": (count(_GERMAN_WORDS), count(_ENGLISH_WORDS - _ALSO_GERMAN))}
    best = max(scores, key=lambda language: scores[language][0])
    hits, english = scores[best]
    return best if hits >= MIN_HITS and hits > 2 * english else "en"


def document_language(text: str, option: str | None = None, configured: str | None = None) -> str:
    """The language of a document. The first that is present decides: the option of the command, the marker of the
    document, the key "language" of the project configuration, the words of the text."""
    return option or language_marker(text) or configured or detect_language(text)


# --------------------------------------------------------------------------------------------
# Spanish word forms
# --------------------------------------------------------------------------------------------

_ACUTE = str.maketrans("aeiou", "áéíóú")


def _accent_last_vowel(stem: str) -> str:
    """The stress of an imperative with a pronoun: "utilic" gives "utilíc" ("utilícelo")."""
    for index in range(len(stem) - 1, -1, -1):
        if stem[index] in "áéíóú":
            return stem
        if stem[index] in "aeiou":
            if stem[index] in "iu" and index > 0 and stem[index - 1] in "aeo":
                index -= 1  # A diphthong: "actualic" has none, "pein" gives "péin".
            return stem[:index] + stem[index].translate(_ACUTE) + stem[index + 1 :]
    return stem


def _soft(stem: str, ending: str) -> str:
    """The spelling of the stem before -e in a verb in -ar: "utiliz" gives "utilic"."""
    if ending == "ar":
        for old, new in (("z", "c"), ("c", "qu"), ("g", "gu")):
            if stem.endswith(old):
                return stem[: -len(old)] + new
    if ending in ("er", "ir") and stem.endswith("g"):
        return stem[:-1] + "j"
    return stem


def verb_forms(infinitive: str) -> set[str]:
    """The frequent forms of a regular Spanish verb, also with a pronoun ("usarlo", "úselo").

    The first person ("accedo") is not in the list: it is rare in documents, and it often has the form of a
    noun ("acceso", "uso")."""
    ending, stem = infinitive[-2:], infinitive[:-2]
    if ending not in ("ar", "er", "ir"):
        return {infinitive}
    soft = _soft(stem, ending)
    pronouns = ("lo", "la", "los", "las", "le", "se")
    if ending == "ar":
        forms = {stem + e for e in ("a", "as", "an", "amos", "ó", "aron", "aba", "aban", "ado", "ada", "ados", "adas", "ando")}
        forms |= {soft + e for e in ("e", "es", "en", "emos", "é")}
        gerund = stem + "ándo"
        imperatives = [_accent_last_vowel(soft) + "e", _accent_last_vowel(stem) + "a"]
    else:
        forms = {stem + e for e in ("e", "es", "en", "ió", "ieron", "ía", "ían", "ido", "ida", "idos", "idas", "iendo", "imos")}
        forms |= {soft + e for e in ("a", "as", "an", "amos")}
        gerund = stem + "iéndo"
        imperatives = [_accent_last_vowel(soft) + "a", _accent_last_vowel(stem) + "e"]
    forms |= {infinitive + e for e in ("", "á", "án", "ás", "emos", "ía", "ían")}
    for pronoun in pronouns:
        forms |= {infinitive + pronoun, gerund + pronoun}
        forms |= {form + pronoun for form in imperatives}
    return forms


def noun_forms(noun: str) -> set[str]:
    if noun.endswith("z"):
        return {noun, noun[:-1] + "ces"}
    if noun.endswith("ión"):
        return {noun, noun[:-2] + "ones"}
    if noun[-1] in "aeiouáéó":
        return {noun, noun + "s"}
    return {noun, noun + "es", noun + "s"}  # "log", "logs"


def adjective_forms(adjective: str) -> set[str]:
    if adjective.endswith("o"):
        return {adjective[:-1] + e for e in ("o", "a", "os", "as")}
    if adjective.endswith("or"):
        return {adjective + e for e in ("", "a", "es", "as")}
    return noun_forms(adjective)


def inflect_spanish(term: str, kind: str | None) -> set[str]:
    """The forms of the first word of a term. The other words do not change: "llevar a cabo"."""
    head, *rest = term.split(" ")
    makers = {"verb": verb_forms, "noun": noun_forms, "adj": adjective_forms}
    heads = makers[kind](head) if kind in makers else {head}
    return {" ".join([form, *rest]) for form in heads}


# --------------------------------------------------------------------------------------------
# Spanish instructions
# --------------------------------------------------------------------------------------------

_REGULAR_VERBS = """abrir acceder activar actualizar agregar ajustar anotar añadir aplicar archivar arrancar arrastrar
    asignar bajar borrar buscar calcular cambiar cancelar cargar clonar colocar comparar compilar completar comunicar
    conceder conectar configurar confirmar consultar copiar crear dejar desactivar descargar descomprimir desconectar
    deshabilitar desinstalar desmontar documentar editar ejecutar eliminar escribir especificar esperar etiquetar
    evitar examinar exportar extender firmar fusionar generar girar grabar guardar habilitar identificar importar
    imprimir incrementar indicar iniciar insertar instalar introducir invocar limpiar llamar llenar localizar marcar
    migrar modificar montar navegar notificar observar parar pausar pegar permitir planificar preparar presionar
    publicar pulsar quitar reanudar recargar registrar reiniciar reintentar rellenar renombrar reparar reservar
    restaurar retirar revisar revocar rotar seleccionar separar sincronizar solicitar subir sumar suprimir tocar
    tomar usar utilizar validar verificar vigilar""".split()
# infinitive: (imperative for "usted", imperative for "tú")
_IRREGULAR_VERBS = {
    "apagar": ("apague", "apaga"), "cerrar": ("cierre", "cierra"), "comprobar": ("compruebe", "comprueba"),
    "conseguir": ("consiga", "consigue"), "construir": ("construya", "construye"), "continuar": ("continúe", "continúa"),
    "convertir": ("convierta", "convierte"), "corregir": ("corrija", "corrige"), "definir": ("defina", "define"),
    "deshacer": ("deshaga", "deshaz"), "desplegar": ("despliegue", "despliega"), "detener": ("detenga", "detén"),
    "distribuir": ("distribuya", "distribuye"), "elegir": ("elija", "elige"), "encender": ("encienda", "enciende"),
    "enviar": ("envíe", "envía"), "establecer": ("establezca", "establece"), "extraer": ("extraiga", "extrae"),
    "hacer": ("haga", "haz"), "incluir": ("incluya", "incluye"), "introducir": ("introduzca", "introduce"),
    "ir": ("vaya", "ve"), "leer": ("lea", "lee"), "mantener": ("mantenga", "mantén"), "medir": ("mida", "mide"),
    "mostrar": ("muestre", "muestra"), "mover": ("mueva", "mueve"), "obtener": ("obtenga", "obtén"),
    "pedir": ("pida", "pide"), "poner": ("ponga", "pon"), "probar": ("pruebe", "prueba"), "reducir": ("reduzca", "reduce"),
    "rehacer": ("rehaga", "rehaz"), "repetir": ("repita", "repite"), "restablecer": ("restablezca", "restablece"),
    "revertir": ("revierta", "revierte"), "seguir": ("siga", "sigue"), "soltar": ("suelte", "suelta"),
    "sustituir": ("sustituya", "sustituye"), "ver": ("vea", "ve"), "volver": ("vuelva", "vuelve"),
    "asegurarse": ("asegúrese", "asegúrate"), "conectarse": ("conéctese", "conéctate"), "registrarse": ("regístrese", "regístrate"),
}


def _imperatives() -> dict[str, dict[str, str]]:
    """Each imperative form without accents: {"usted": {form: infinitive}, "tú": ..., "infinitive": ...}."""
    table: dict[str, dict[str, str]] = {"usted": {}, "tú": {}, "infinitive": {}}
    verbs = {}
    for infinitive in _REGULAR_VERBS:
        ending, stem = infinitive[-2:], infinitive[:-2]
        soft = _soft(stem, ending)
        verbs[infinitive] = (soft + "e", stem + "a") if ending == "ar" else (soft + "a", stem + "e")
    verbs.update(_IRREGULAR_VERBS)
    for infinitive, (usted, tu) in verbs.items():
        table["usted"][strip_accents(usted)] = infinitive
        table["tú"][strip_accents(tu)] = infinitive
        table["infinitive"][infinitive] = infinitive
    return table


IMPERATIVES = _imperatives()
_PRONOUN_RE = re.compile(r"(?:se|te)?(?:lo|la|los|las|le|les)$|(?:se|te)$")


def verb_address(word: str) -> str | None:
    """The form of an instruction verb: "usted" ("abra", "ábralo"), "tú" ("abre"), "infinitive" ("abrir"), or None."""
    plain = strip_accents(word.lower())
    candidates = [plain]
    short = _PRONOUN_RE.sub("", plain)
    if short != plain:
        candidates.append(short)
    for form in candidates:
        for address in ("infinitive", "usted", "tú"):
            if form in IMPERATIVES[address]:
                return address
    return None


OBJECT_STARTERS_ES = set(
    """el la los las un una unos unas este esta estos estas ese esa esos esas su sus tu tus cada todo toda todos todas
    ambos ambas otro otra al del a de que en con clic doble solo dos tres cuatro cinco si x cualquier ningún ninguna
    como desde hasta para por sobre""".split()
)
CONDITION_STARTERS_ES = re.compile(
    r"^(si|cuando|después de|antes de|para|en|desde|hasta|una vez|mientras|a menos que|salvo que|durante|con|al|tras"
    r"|a partir de|por|de)\b",
    re.IGNORECASE,
)
# "Compruebe si" asks a question. It is not a condition after the command.
_WHETHER = "".join(
    rf"(?<!{verb})" for verb in
    ("compruebe", "comprueba", "comprobar", "verifique", "verifica", "verificar", "indique", "indica", "indicar", "determine",
     "vea", "ver", "examine", "examina", "revise", "revisa", "pregunte", "decida", "consulte", "confirme", "solo", "sólo", "incluso", "como")
)
LATE_CONDITION_ES = re.compile(
    rf"{_WHETHER}\s(si|cuando|una vez que|a menos que|salvo que)\s|\s(antes de que|después de que)\s", re.IGNORECASE
)
SMALL_WORDS_ES = set("a al ante bajo con contra de del desde e el en entre hacia hasta la las lo los ni o para por que se según sin sobre su sus tras u un una y".split())
SIGNAL_WORDS_ES = {"ADVERTENCIA", "PRECAUCIÓN", "PELIGRO", "ATENCIÓN", "NOTA", "IMPORTANTE", "AVISO", "CONSEJO"}
RISK_ES = r"ADVERTENCIA|PRECAUCIÓN|PELIGRO|ATENCIÓN"
UI_BEFORE_ES = re.compile(
    r"(?:\b(?:clic\s+en|clic\s+(?:derecho\s+)?sobre|pulse|pulsa|pulsar|presione|presiona|presionar|seleccione|selecciona|seleccionar|"
    r"elija|elige|elegir|toque|toca|abra|abre|abrir|introduzca|introduce|escriba|escribe|marque|marca|desmarque|vaya\s+a|ve\s+a|"
    r"en|de|del|desde|bajo|a|al|el|la|los|las|y|o|botón|pestaña|menú|campo|opción|página|cuadro|ventana|enlace|icono|panel|"
    r"lista|sección|columna|casilla|tecla|etiqueta|llamado|llamada)|>|,)\s*$",
    re.IGNORECASE,
)
TERMS_HEADING_ES = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:términos|glosario|abreviaturas|siglas|definiciones)\b", re.IGNORECASE)
ANSWER_HEADING_ES = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s+)?(?:respuesta|resumen|datos\s+clave|resultados?|hallazgos|conclusión|conclusiones)\b", re.IGNORECASE
)

# --------------------------------------------------------------------------------------------
# Spanish numbers
# --------------------------------------------------------------------------------------------

_SPACE = "[ \u00a0\u202f\u2009]"  # Space, no-break space, narrow no-break space, thin space
_THOUSANDS_RE = re.compile(rf"(?<![\w.,-])([1-9]\d{{0,2}})((?:\.\d{{3}})+|(?:{_SPACE}\d{{3}})+)(,\d+)?(?![\w]|[.,]\d)")
_DECIMAL_RE = re.compile(r"(?<![\w.,-])(\d+),(\d{1,2}|\d{4,}|(?<=0,)\d{3})(?![\w]|[.,]\d)")


def _join_thousands(match: re.Match) -> str:
    first, groups, decimals = match.groups()
    if groups.count(".") == 3:
        return match.group(0)  # An IP address, for example 192.168.100.100
    number = first + re.sub(r"\D", "", groups)
    return number + ("." + decimals[1:] if decimals else "")


def normalize_numbers(text: str) -> str:
    """Spanish numbers in the form of the fact check: "1.800" and "1 800" give "1800", and "99,9 %" gives "99.9 %".

    A point before three digits is a separator of thousands. "1,800" stays as it is: in Mexico and in a part of
    Central America, the comma separates the thousands. The number of lines does not change."""
    text = re.sub("(?<=\\d)[\u00a0\u202f\u2009](?=[^\\W\\d_]|%)", " ", text)
    text = _THOUSANDS_RE.sub(_join_thousands, text)
    return _DECIMAL_RE.sub(r"\1.\2", text)


def outside_code(change, text: str) -> str:
    """Apply a function to the text outside code. Code blocks and inline code stay as they are."""

    def prose(lines: list[str]) -> str:
        parts = re.split(r"(`[^`\n]+`)", "\n".join(lines))
        return "".join(part if index % 2 else change(part) for index, part in enumerate(parts))

    lines = text.split("\n")
    result, position = [], 0
    for fence in fences(lines):
        if fence.last is not None:
            result += [prose(lines[position : fence.first])] if fence.first > position else []
            result += lines[fence.first : fence.last + 1]
            position = fence.last + 1
    result += [prose(lines[position:])] if position < len(lines) else []
    return "\n".join(result)


def normalize_prose_numbers(text: str) -> str:
    """normalize_numbers for the text outside code."""
    return outside_code(normalize_numbers, text)


# --------------------------------------------------------------------------------------------
# German word forms
# --------------------------------------------------------------------------------------------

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


INFLECT = {"es": inflect_spanish, "de": inflect_german}

# --------------------------------------------------------------------------------------------
# German instructions
# --------------------------------------------------------------------------------------------

_VERBS_DE = """abonnieren aktivieren aktualisieren analysieren archivieren beachten beantragen bearbeiten beenden beginnen benachrichtigen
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
INFINITIVES_DE = set(_VERBS_DE) | {"sehen", "lassen"}
DU_IMPERATIVES = {"lass", "halt"} | {
    form for verb in INFINITIVES_DE for form in
    ({_IRREGULAR_DU[verb]} if verb in _IRREGULAR_DU else {verb[:-1]} if verb.endswith("en") else {verb[:-1] + "e", verb[:-3] + "le"})
}
# These forms are also nouns. They are instructions only before an object: "Suche die Datei".
_ALSO_NOUNS_DE = {"folge", "frage", "suche", "lade", "fahre", "halt", "drucke", "liste", "messe"}
# "Können Sie" and "sehen Sie" after a condition are statements: "Wenn der Test fertig ist, sehen Sie das Ergebnis."
_NOT_IMPERATIVE_DE = set(
    """haben hatten hätten sind waren wären werden würden können könnten müssen müssten sollen sollten dürfen dürften möchten mögen
    wollen brauchen benötigen sehen finden erhalten bekommen wissen kennen sparen erreichen erkennen bestimmen""".split()
)
_VERB_SIE = r"(?:\w+(?:en|rn|ln)|[Ss]eien)\s+Sie\b"
_SIE_RE = re.compile(
    rf"(?:(?:bitte|dann|danach|anschließend|zuerst|zunächst|jetzt|nun)\s+)?(?:\w+(?:en|rn|ln)\s+und\s+)?(?={_VERB_SIE})(\w+)", re.IGNORECASE
)
DU_PRONOUN_RE = re.compile(r"(?<![\w-])(?:[Dd]u|[Dd]ich|[Dd]ir|[Dd]eine?[nmrs]?)(?![\w-])")
OBJECT_STARTERS_DE = set(
    """der die das den dem des ein eine einen einem einer dein deine deinen deinem deiner ihr ihre ihren ihrem ihrer dich dir sich
    alle jede jeden jedes diese diesen dieses dieser beide auf in im mit zu zum zur nach von vom aus bis x""".split()
)
CONDITION_STARTERS_DE = re.compile(
    r"^(wenn|falls|sobald|sofern|nachdem|bevor|ehe|solange|während|um|für|in|im|auf|mit|nach|vor|bei|beim|zum|zur|ab|seit|unter"
    r"|über|von|vom|aus|ohne|durch|an|am|bis|sollte|sollten)\b",
    re.IGNORECASE,
)
# "Nur, wenn" and "auch wenn" do not give the condition of the command.
LATE_CONDITION_DE = re.compile(r"(?<!\bnur)(?<!\bdann)(?<!\bauch),\s+(wenn|falls|sobald|sofern|nachdem|bevor|ehe)\s", re.IGNORECASE)
_SECOND_SIE_RE = re.compile(rf"(?:,|\bund)\s+(?:dann\s+|danach\s+|anschließend\s+)?(?={_VERB_SIE})(\w+)")
_SECOND_VERB_RE = re.compile(
    r"\bund\s+(?:dann\s+|danach\s+|anschließend\s+)?([a-zäöüß]+)\s+(?:der|die|das|den|dem|eine?[nmr]?|[Ii]hre?[nmr]?|deine?[nmr]?|X)\b"
)


def german_command(sentence: str) -> tuple[str, bool]:
    """The command without its leading condition. The command starts at the verb before "Sie": "Wenn A, der B, fehlt, starten Sie C"."""
    text = sentence.strip()
    if not CONDITION_STARTERS_DE.match(text):
        return text, False
    command = re.search(rf",\s+(?:so\s+|dann\s+)?(?={_VERB_SIE})", text)
    if command:
        return text[command.end():], True
    stripped = False
    while CONDITION_STARTERS_DE.match(text) and "," in text[:150]:
        text = text[text.index(",") + 1 :].strip()
        stripped = True
    return text, stripped


def is_german_infinitive(word: str) -> bool:
    """True for a known verb, also with a separable prefix: "starten", "herunterladen". A noun starts with a capital letter."""
    return word in INFINITIVES_DE or split_prefix(word)[1] in INFINITIVES_DE


def german_address(sentence: str) -> str | None:
    """The form of an instruction: "Sie" ("Öffnen Sie die Datei"), "du" ("Öffne die Datei"), "infinitive" ("Datei öffnen"), or None."""
    text, _ = german_command(sentence)
    polite = _SIE_RE.match(text)
    if polite:
        return None if polite.group(1).lower() in _NOT_IMPERATIVE_DE or text.rstrip().endswith("?") else "Sie"
    words = [word.strip(".,:;!?\"'*()„“»«") for word in text.split()]
    words = [word for word in words if word and word.lower() != "bitte"]
    if not words or re.search(r"\bSie\b", text):
        return None
    first = words[0].lower()
    if first in DU_IMPERATIVES and (first not in _ALSO_NOUNS_DE or (len(words) > 1 and words[1].lower() in OBJECT_STARTERS_DE)):
        return "du"
    if is_german_infinitive(words[-1]) or (is_german_infinitive(first) and len(words) > 1):
        return "infinitive"
    return None


def has_second_action(command: str, address: str | None) -> bool:
    """SEN-02: "Öffnen Sie die Datei und speichern Sie die Kopie", "Stoppen und entfernen Sie den Container"."""
    if address == "Sie":
        if re.match(rf"\w+(?:en|rn|ln)\s+und\s+{_VERB_SIE}", command):
            return True
        if any(match.group(1).lower() not in _NOT_IMPERATIVE_DE for match in _SECOND_SIE_RE.finditer(command)):
            return True
        return any(is_german_infinitive(match.group(1)) for match in _SECOND_VERB_RE.finditer(command))
    if address == "du":
        return any(match.group(1) in DU_IMPERATIVES for match in _SECOND_VERB_RE.finditer(command))
    if address == "infinitive":
        parts = [part.split() for part in re.split(r"\s+und\s+", command.rstrip(" .:"))]
        return len(parts) > 1 and all(part and is_german_infinitive(part[-1]) for part in parts[-2:])
    return False


SMALL_WORDS_DE = set(
    """ab als am an auf aus bei beim bis das dem den der des die durch ein eine einem einen einer für gegen im in ist mit nach oder
    ohne seit über um und unter vom von vor wie zu zum zur""".split()
)
SIGNAL_WORDS_DE = {"GEFAHR", "WARNUNG", "VORSICHT", "ACHTUNG", "HINWEIS", "WICHTIG", "TIPP"}
RISK_DE = r"GEFAHR|WARNUNG|VORSICHT|ACHTUNG"
UI_BEFORE_DE = re.compile(
    r"(?:\b(?:auf|in|im|unter|von|vom|aus|bei|zu|zur|zum|Sie|und|oder|der|die|das|den|dem|dann|namens|Schaltfläche|Registerkarte|"
    r"Menü|Menüpunkt|Feld|Option|Seite|Dialogfeld|Dialog|Fenster|Link|Symbol|Liste|Abschnitt|Spalte|Kontrollkästchen|Taste|Bereich|"
    r"Einstellung|klicke|wähle|drücke|öffne|aktiviere|deaktiviere|tippe)|>|,)\s*$",
    re.IGNORECASE,
)
UI_AFTER_DE = re.compile(
    r"^-?\s*(?:Schaltfläche|Registerkarte|Menü|Feld|Option|Seite|Dialogfeld|Fenster|Link|Symbol|Liste|Spalte|Taste|Button|aus\b|ein\b)"
)
TERMS_HEADING_DE = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:begriffe|glossar|abkürzungen|definitionen|terminologie)\b", re.IGNORECASE)
ANSWER_HEADING_DE = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s+)?(?:antwort|zusammenfassung|kurzfassung|eckdaten|das\s+wichtigste|ergebnis|ergebnisse|befunde|fazit)\b",
    re.IGNORECASE,
)

# --------------------------------------------------------------------------------------------
# German periods, numbers, and compounds
# --------------------------------------------------------------------------------------------

_MONTH_DE = r"(?:Jan|Jän|Feb|Mär|Apr|Mai|Jun|Jul|Aug|Sep|Okt|Nov|Dez)[a-zä]*"
# The period of an abbreviation or of an ordinal number does not end a sentence: "z. B.", "am 12. November".
_INNER_PERIOD_RE = re.compile(
    r"(?<![\w.])(?:z\.\s?B|d\.\s?h|u\.\s?a|v\.\s?a|i\.\s?d\.\s?R|o\.\s?g|s\.\s?[ou]|bzw|ggf|evtl|inkl|exkl|zzgl|ca|vgl|bspw|sog)"
    r"\.(?=\s+\S)"
    r"|(?<![\w.])(?:Nr|max|min|mind|Abs|Art|Kap)\.(?=\s+\d)"
    r"|(?<![\w.])(?:usw|etc|o\.\s?ä|u\.\s?ä)\.(?=\s+[a-zäöüß])"
    rf"|(?<![\w.,])\d{{1,2}}\.(?=\s+(?:[a-zäöüß]|{_MONTH_DE}\b|Quartal\b|Jahrhundert\b|Mal\b))"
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


NORMALIZE_PROSE = {"es": normalize_prose_numbers, "de": lambda text: outside_code(normalize_german, text)}
