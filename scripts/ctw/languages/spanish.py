"""Spanish: the word forms, the numbers, and the rules ESP-01 to ESP-03."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ctw.languages.base import CountProfile, FactProfile, Language, LintProfile
from ctw.languages.english import UI_AFTER as ENGLISH_UI_AFTER
from ctw.languages.english import UI_BEFORE as ENGLISH_UI_BEFORE
from ctw.languages.shared import (
    DATES,
    NUMBER_WORD_RE,
    NUMBER_WORDS,
    STEM_LENGTH,
    UNITS,
    has_title_case,
    normalize_numbers,
    outside_code,
    report_forms_of_address,
    report_late_condition,
    report_second_action,
    stems,
    strip_accents,
    strip_conditions,
    without_lead_code,
)
from ctw.markdown import sentence_spans

if TYPE_CHECKING:
    from ctw.lint.page import Page

FUNCTION_WORDS = frozenset(
    """el la los las del que una unas unos con por para se es está están son y en al como su sus si cuando lo le
    este esta estos estas cada más pero o sin sobre entre desde hasta después antes también según ya debe puede
    haga clic""".split()
)
# Spanish needs more words for the same content. On six pages of the Kubernetes and MDN documentation, the mean
# sentence has 18.1 words in Spanish and 16.4 in English (factor 1.1). These limits stop the same share of sentences.
LIMITS = {"standard": (28, 33), "strict": (22, 28)}
CONDITION_STARTERS = re.compile(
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
LATE_CONDITION = re.compile(
    rf"{_WHETHER}\s(si|cuando|una vez que|a menos que|salvo que)\s|\s(antes de que|después de que)\s", re.IGNORECASE
)
SMALL_WORDS = frozenset("a al ante bajo con contra de del desde e el en entre hacia hasta la las lo los ni o para por que se según sin sobre su sus tras u un una y".split())
UI_BEFORE = re.compile(
    r"(?:\b(?:clic\s+en|clic\s+(?:derecho\s+)?sobre|pulse|pulsa|pulsar|presione|presiona|presionar|seleccione|selecciona|seleccionar|"
    r"elija|elige|elegir|toque|toca|abra|abre|abrir|introduzca|introduce|escriba|escribe|marque|marca|desmarque|vaya\s+a|ve\s+a|"
    r"en|de|del|desde|bajo|a|al|el|la|los|las|y|o|botón|pestaña|menú|campo|opción|página|cuadro|ventana|enlace|icono|panel|"
    r"lista|sección|columna|casilla|tecla|etiqueta|llamado|llamada)|>|,)\s*$",
    re.IGNORECASE,
)
TERMS_HEADING = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:términos|glosario|abreviaturas|siglas|definiciones)\b", re.IGNORECASE)
ANSWER_HEADING = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s+)?(?:respuesta|resumen|datos\s+clave|resultados?|hallazgos|conclusión|conclusiones)\b", re.IGNORECASE
)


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


def normalize_prose_numbers(text: str) -> str:
    """normalize_numbers for the text outside code."""
    return outside_code(normalize_numbers, text)


def spanish_address(sentence: str) -> str | None:
    """The form of the instruction verb at the start of a Spanish sentence: "usted", "tú", "infinitive", or None."""
    text, _ = strip_conditions(sentence, CONDITION_STARTERS)
    words = [word.strip(".,:;!?¿¡\"'*()") for word in text.split()[:2]]
    if words and words[0].lower() == "no":
        words = words[1:]
    return verb_address(words[0]) if words else None


def is_instruction(sentence: str) -> bool:
    """"Abre" is also "it opens", and "Abrir" can be a noun. Only the form for "usted" shows an instruction.
    The steps of a numbered list are instructions in each form."""
    return spanish_address(sentence) == "usted"


def check_instruction(page: Page, sentence: str, start: int, end: int) -> None:
    """SEN-02 and PRO-02 for a Spanish instruction."""
    body = sentence.strip()
    command, has_condition = strip_conditions(body, CONDITION_STARTERS)
    address = spanish_address(command)
    rest = command[command.find(" "):] if " " in command else ""
    for match in re.finditer(
        r"(?:,\s+(?:y\s+)?(?:después\s+|luego\s+)?|\s+y\s+(?:después\s+|luego\s+|a\s+continuación,?\s+)?)([^\W\d_]+)"
        r"\s+(?:el|la|los|las|un|una|su|sus|este|esta|estos|estas|todos|todas|X)\b",
        rest,
    ):
        if address and verb_address(match.group(1)) == address:
            report_second_action(page, start, end)
            break
    late = None if has_condition else LATE_CONDITION.search(body)
    if late and late.start() > 0:
        report_late_condition(page, start, end, late.group(1) or late.group(2))


def check_document(page: Page) -> None:
    """ESP-01: one form of address. ESP-02: opening question marks. ESP-03: separators in numbers."""
    found: dict[str, list[tuple[int, int]]] = {}
    for block in page.blocks:
        if block.kind not in ("paragraph", "item"):
            continue
        for start, end in sentence_spans(page.doc, block)[:1] if block.ordered else sentence_spans(page.doc, block):
            address = spanish_address(without_lead_code(page.doc.length[start:end]))
            if address == "usted" or (address and block.kind == "item" and block.ordered):
                found.setdefault(address, []).append((start, end))
    report_forms_of_address(
        page, "ESP-01", found, "Use one form in the full document. Default: the imperative for \"usted\" (\"Abra\").",
    )
    text = page.doc.length
    for match in re.finditer(r"(?<=[\w)])\?", text):
        before = max(text.rfind(mark, 0, match.start()) for mark in ".!?\n")
        if "¿" not in text[before + 1 : match.start()]:
            page.add("error", "ESP-02", match.start(), match.end(), "Question without the opening mark \"¿\"", "Add \"¿\".")
    for match in re.finditer(r"(?<![\w.,-])(?<!versión )[1-9]\d{0,2}(?:(?:\.\d{3})+|(?:,\d{3})+)(?![\w]|[.,]\d)", page.doc.words):
        page.add(
            "warning", "ESP-03", match.start(), match.end(), "Point or comma between the thousands",
            "Write a space: \"30 000\". For four digits, write no space: \"1800\". If it is a decimal number, keep it.",
        )


def stem_spanish(word: str) -> str:
    """The word without accents, plural, and gender: "archivos" and "archivo" give "archiv"."""
    word = strip_accents(word.lower())
    if len(word) > 4:
        word = re.sub(r"(?:es|[aeo]s?)$", "", word)
    return word[:STEM_LENGTH]


# Without accents, because stems() removes them.
STOPWORDS = frozenset(
    """ademas ahora algo algun alguna algunas alguno algunos alli ambos ante antes aqui asi aun aunque bajo bien
    cada como con contra cual cuales cualquier cuando cuanto debe deben debera del desde despues donde durante
    ella ellas ellos entonces entre era eran esa esas ese eso esos esta estan estar estas este esto estos fue
    fueron habia han hace hacer haga hasta hay las les los luego mas menos mientras mismo misma mucho muy nada
    ningun ninguna nos nosotros nuestro otra otras otro otros para pero poco por porque pueda puede pueden pues
    que quien sea sean ser sera seran segun ser siempre sin sino sobre solo son sus tal tambien tan tanto tiene
    tienen toda todas todo todos tras una unas uno unos usa usan usar use usted vez ver
    apartado archivo caso casos documento ejemplo ejemplos elemento elementos item nota notas pagina parte partes
    paso pasos seccion siguiente siguientes tabla tablas texto tipo tipos valor valores
    primer primera primero segunda tercero ultimo ultima nuevo nueva dos tres""".split()
)
COUNT_WORDS = {
    "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10,
    "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "dieciséis": 16, "diecisiete": 17,
    "dieciocho": 18, "diecinueve": 19, "veinte": 20,
}
# In Spanish, the noun comes directly after the number: "cinco clústeres sin propietario".
COUNT_RE = re.compile(r"\b(" + "|".join(COUNT_WORDS) + r"|\d{1,2})\s+(?:(?:nuevos|nuevas|siguientes|últimos|últimas|primeros|primeras)\s+)?([^\W\d_][\w-]*s)\b", re.IGNORECASE)
NOT_ITEMS = frozenset({
    "días", "semanas", "meses", "años", "horas", "minutos", "segundos", "palabras", "vistas", "usuarios", "personas",
    "veces", "medidas", "diapositivas", "secciones", "apartados", "pasos", "líneas", "campos", "versiones", "milisegundos",
})
REFERENCE_BEFORE = re.compile(r"\b(?:de|entre|desde|en|que|con)\s+(?:los\s+|las\s+|estos\s+|estas\s+|todos\s+los\s+)?$", re.I)
_ITEM = r"[\w-]+(?:\s+[\w-]+){0,3}"


SPANISH = Language(
    code="es",
    name="Spanish",
    function_words=FUNCTION_WORDS,
    also_english=frozenset(),
    lint=LintProfile(
        limits=LIMITS,
        lexicon_folder="es/",
        spelling_variants=False,
        inflect=inflect_spanish,
        signal_words=frozenset({"ADVERTENCIA", "PRECAUCIÓN", "PELIGRO", "ATENCIÓN", "NOTA", "IMPORTANTE", "AVISO", "CONSEJO"}),
        risk_words="ADVERTENCIA|PRECAUCIÓN|PELIGRO|ATENCIÓN",
        note_words="NOTA|Nota",
        faq_words="preguntas frecuentes",
        terms_heading=TERMS_HEADING,
        answer_heading=ANSWER_HEADING,
        note_requirement=re.compile(r"\b(debe|deben|tiene que|tienen que)\b"),
        # "acuerdo de nivel de servicio (SLA, por sus siglas en inglés)", "SLA significa ..."
        definitions=re.compile(
            r"\(([A-ZÁÉÍÓÚÑ][\w&-]*[A-ZÁÉÍÓÚÑ0-9]),|(?<![\w&-])([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9&]*[A-ZÁÉÍÓÚÑ0-9])\s+"
            r"(?:significa|quiere decir|es la sigla de|\((?=[a-záéíóúñ]))"
        ),
        capitals="A-ZÁÉÍÓÚÑÜ",
        after_abbreviation=r"(?![\w&-])",
        # No comma before "y": "a, b, c y d"
        enumeration=re.compile(rf"(?:\b{_ITEM},\s+){{2,}}{_ITEM}\s+(?:y|e|o|u)\s+[\w-]+"),
        list_item_end=re.compile(r"(,|;|\by|\bo)$"),
        list_item_end_message="List item ends with a comma, a semicolon, or a conjunction",
        ui_before=(UI_BEFORE, ENGLISH_UI_BEFORE),
        ui_after=(ENGLISH_UI_AFTER,),
        sentence_dash=None,
        closing_quote_after=None,
        quotation_advice="Use « » or straight quotation marks.",
        mask_length=None,
        is_title_case=lambda text: has_title_case(text, SMALL_WORDS),
        is_instruction=is_instruction,
        check_instruction=check_instruction,
        check_document=check_document,
    ),
    facts=FactProfile(
        units=UNITS,
        number_words=NUMBER_WORDS,
        number_word_re=NUMBER_WORD_RE,
        dates=DATES,
        content_words=lambda text: stems(text, STOPWORDS, stem_spanish, UNITS),
        normalize_prose=normalize_prose_numbers,
        currency_words={"dólares": "USD", "libras": "GBP"},
        condition_words="si|cuando|a menos que|salvo que|en caso de",
        relative_dates=r"ayer|anoche|hoy|esta (?:mañana|tarde|noche)|"
        r"(?:la|el) (?:semana|mes|año) (?:pasad[oa]|próxim[oa]|que viene)|hace \d+ (?:días|semanas|meses)",
        not_names=frozenset({
            "ADVERTENCIA", "PRECAUCIÓN", "PELIGRO", "ATENCIÓN", "NOTA", "IMPORTANTE", "AVISO", "CONSEJO",
            "DEBE", "DEBEN", "DEBERÍA", "DEBERÍAN", "PUEDE", "PUEDEN", "NO", "PENDIENTE",
        }),
        section_words="[Ss]ecci(?:ón|ones)|[Aa]partados?",
        section_joiners="y|o|a",
        range_words="al?",
    ),
    counts=CountProfile(
        number_words=COUNT_WORDS,
        count_re=COUNT_RE,
        not_items=NOT_ITEMS,
        reference_before=REFERENCE_BEFORE,
        table_words=re.compile(r"\b(tabla|siguientes?|a continuación)\b"),
        section_words="[Ss]ecci(?:ón|ones)|[Aa]partados?|[Pp]asos?",
        skip_label=re.compile(r"^(?:Sección|Secciones|Apartado|Paso|Pasos|Versión|Tabla|Figura)\b", re.I),
        after_label=r"vistas|usuarios|días|de\b",
    ),
)
