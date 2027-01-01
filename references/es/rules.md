# Rules for Spanish documents

Read this file for each task with a Spanish document. The rules of SKILL.md apply also to Spanish. This file gives the differences: the Spanish form of a rule, the rules that do not apply, and the rules ESP-01 to ESP-03 for Spanish only.

Write a document in one language. Do not translate the terms of the project, UI labels, code, or messages (VOC-04, PRO-06). Use words that all Spanish-speaking countries know. If the readers are in one country, use the words of that country.

## Limits for Spanish

Spanish needs approximately 10 % more words than English for the same content. The other limits do not change.

| Item | Standard profile | Strict profile |
|---|---|---|
| Sentence in an instruction or a risk notice | 28 words | 22 words |
| Sentence in information text, a note, or a table cell | 33 words | 28 words |

If the source is in English, LEN-01 does not apply. The fact check then compares only the values, not the sentences. Compare the statements yourself, or use a fact ledger.

## ESP-01 Use one form of address

Use the imperative for "usted" in instructions: "Abra el archivo". If the project uses "tú" ("Abre el archivo") or the infinitive ("Abrir el archivo"), use the form of the project. Do not mix the forms in one document.

- Do not write the pronoun: "Puede cambiar el puerto", not "Usted puede cambiar el puerto".
- Prohibition: "No" + verb: "No ejecute este comando en producción".
- Do not use the impersonal imperative or "se debe": "Instale el agente", not "Instálese el agente" and not "Se debe instalar el agente".

## ESP-02 Write the opening question mark

Write "¿" at the start of each question, also in a heading of an FAQ. SLP-07 and SLP-11 apply: no questions in the text, and no exclamations.

## ESP-03 Write numbers in one format

- Put a space between the thousands: "30 000". Do not use a space for four digits: "1800".
- Use one decimal sign in the full document: a comma ("99,9 %") or a point ("99.9 %"). Both are correct. Follow the project or the country of the readers.
- Put a space before the percent sign and before a unit: "18 %", "50 MB".
- Values in code, commands, and output stay as they are.
- Dates: "12 de noviembre de 2026" in a sentence, "2026-11-12" in a table. The names of months and days start with a small letter.

## Words in Spanish

The full word tables are in `word-replacements.md` and `slop-lexicon.md` in this folder. Search them for a word. Do not read them in full.

| Rule | Not | Write |
|---|---|---|
| VOC-01 | "utilizar", "realizar una prueba", "proceder a instalar" | "usar", "probar", "instalar" |
| VOC-01 | "con el fin de", "en base a", "debido a que" | "para", "según", "porque" |
| VOC-02 | "por encima de 80" | "más de 80" |
| VOC-08 | "deployar", "testear", "levantar el servidor" | "desplegar", "probar", "iniciar el servidor" |
| VOC-12 | "usuarios/as", "usuari@s", "lista negra" | "el equipo", "quien usa la API", "lista de bloqueados" |
| VOC-13 | "p. ej.", "etc.", "in situ" | "por ejemplo", the full list, "en el lugar" |
| VOC-14 | "soportar", "librería", "asumir que", "eventualmente" | "admitir", "biblioteca", "suponer que", "al final" |

An English term is correct if the project or the profession has no Spanish word in common use: "commit", "pull request". Use the same term in the full document (VOC-03).

## Grammar in Spanish

| Rule | Spanish form | Not | Write |
|---|---|---|---|
| GRM-03 | No chains with "ser" + participle | "El token debe ser renovado" | "Renueve el token" |
| GRM-04 | Active voice. If the actor is not important, "se" + verb, without "por" | "La solicitud es validada por el servidor" | "El servidor valida la solicitud" |
| GRM-05 | A gerund only shows how, at the same time | "El script falló, dejando archivos" | "El script falló y dejó archivos" |
| GRM-05 | No gerund for a noun | "un archivo conteniendo la lista" | "un archivo que contiene la lista" |
| GRM-06 | Verbs, not nouns | "realizar la instalación" | "instalar" |
| GRM-08 | "Debe", "puede", "no" + imperative | "debería", "deberá", "debe de" | "debe" |
| GRM-10 | "Asegúrese de que", "es posible que" | "asegúrese que" | "asegúrese de que" |
| GRM-11 | Repeat the noun | "el estado del mismo", "dicho servicio" | "su estado", "este servicio" |
| SEN-07 | "Y", "pero", "o", "por eso", "porque", "si", "cuando" | "asimismo", "no obstante", "por ende" | "también", "pero", "por eso" |

Also obey these rules:

- Keep the subjunctive where the grammar needs it: "Cuando el proceso termine, abra el registro". Do not use the future subjunctive: "si hubiere errores".
- Do not put more than two phrases with "de" in a row (VOC-11). Write "el límite de conexiones que tiene el servidor", not "el límite del número de conexiones del grupo del servidor".
- No comma before "y" or "o" in a series: "la API, la cola y la base de datos".
- Write headings in sentence case: "Requisitos previos", not "Requisitos Previos".
- Keep the accents, also on capital letters: "PRECAUCIÓN".
- Use « » or straight quotation marks. Use one type in the full document.

These rules have no Spanish form: contractions (SEN-05), the possessive with "'s" (GRM-13), hyphens in compound modifiers (PUN-02), and the US and UK variants (VOC-09). For VOC-09, use "solo" and "este" without an accent, and "clúster", "guion".

## Risk notices and requirement keywords

| English | Spanish |
|---|---|
| WARNING | ADVERTENCIA |
| CAUTION | PRECAUCIÓN |
| NOTE | NOTA |
| MUST, MUST NOT | DEBE, NO DEBE |
| SHOULD, SHOULD NOT | DEBERÍA, NO DEBERÍA |
| MAY | PUEDE |

If the project uses the English signal words, keep them. RFC 2119 has no official Spanish text. In specification mode, give the English keyword for each Spanish keyword at the start of the document.

## Section names

Use the skeletons of `../document-types.md` with these names:

| English | Spanish |
|---|---|
| Key facts, Summary, Result | Datos clave, Resumen, Resultado |
| Requirements, Prerequisites | Requisitos, Requisitos previos |
| Installation, Usage, Configuration | Instalación, Uso, Configuración |
| Purpose, Steps, Check | Objetivo, Pasos, Comprobación |
| Rollback, Troubleshooting | Reversión, Solución de problemas |
| Context, Options, Decision, Consequences | Contexto, Opciones, Decisión, Consecuencias |
| Impact, Timeline, Cause, Resolution | Impacto, Cronología, Causa, Resolución |
| Actions, Owner, Due date, Status | Acciones, Responsable, Fecha límite, Estado |
| Breaking changes, New features, Fixed problems | Cambios incompatibles, Funciones nuevas, Problemas corregidos |
| Not done or not verified, Limits | No hecho o no verificado, Límites |
| Open questions, Risks | Preguntas abiertas, Riesgos |
| None, Not known, Not measured | Ninguno, No se sabe, No medido |

## Example

- Not: "Cabe destacar que, con el fin de garantizar la seguridad, se deberá proceder a la renovación del token, el cual es utilizado por el agente."
- Write: "Renueve el token del agente cada 90 días. Si el token caduca, el agente no puede enviar datos."

The value "90 días" must come from the source. Do not invent a value to make a sentence concrete.
