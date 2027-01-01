# Rules for German documents

Read this file for each task with a German document. The rules of SKILL.md apply also to German. This file gives the differences: the German form of a rule, the rules that do not apply, and the rules DEU-01 to DEU-03 for German only.

Write a document in one language. Do not translate the terms of the project, UI labels, code, or messages (VOC-04, PRO-06). Use words that readers in Germany, Austria, and Switzerland know. If the readers are in one country, use the words and the spelling of that country.

## Limits for German

The limits are the same as for English: 25 and 30 words, and 20 and 25 words in the strict profile. A German sentence has approximately the same number of words, but the words are longer.

- Keep the two parts of a verb near each other: not more than 8 words between them. Not "Schalten Sie den Server, der die Anfragen der Kunden verarbeitet, aus", but "Schalten Sie den Anfrageserver aus".
- Write not more than one subordinate clause in a sentence. Do not put a clause into a clause.

If the source is in another language, LEN-01 does not apply. The fact check then compares only the values, not the sentences. Compare the statements yourself, or use a fact ledger.

## DEU-01 Use one form of address

Use the imperative with "Sie" in instructions: "Öffnen Sie die Datei". If the project uses "du" ("Öffne die Datei") or the infinitive ("Datei öffnen"), use the form of the project. Do not mix the forms in one document.

- Prohibition: "Löschen Sie diese Datei nicht" or "Sie dürfen diese Datei nicht löschen". "Sie müssen nicht" means that an action is not necessary. It is not "you must not".
- Do not use "man" or "ist zu" + infinitive: "Erneuern Sie das Token", not "Das Token ist zu erneuern".

## DEU-02 Write compounds as one word or with hyphens

- Do not write a space in a compound: "API-Schlüssel", "JSON-Datei", "Open-Source-Projekt". The name of a product stays as it is.
- Use a hyphen after an abbreviation, a number, or an English word: "40-GB-Datei", "Pull-Request-Vorlage". Write common compounds as one word: "Datenbankserver".
- Use not more than three parts (VOC-11): "Zeitüberschreitung der Datenbankverbindung", not "Datenbankverbindungszeitüberschreitung".
- Use the same form of a compound in the full document (VOC-03).

## DEU-03 Write numbers in one format

- Put a space between the thousands: "30 000". A point is also correct: "30.000". Use one of them in the full document. Do not divide a number with four digits: "1800".
- Use a comma as the decimal sign: "99,9 %". A comma before three digits changes the value: "1,800" is 1.8. For readers in Switzerland, write "30'000" and "99.9 %".
- Put a space before the percent sign and before a unit: "18 %", "50 MB".
- Values in code, commands, and output stay as they are.
- Dates and times: "12. November 2026" and "14:30 Uhr" in a sentence, "2026-11-12" in a table.

## Words in German

The full word tables are in `word-replacements.md` and `slop-lexicon.md` in this folder. Search them for a word. Do not read them in full.

| Rule | Not | Write |
|---|---|---|
| VOC-01 | "einen Test durchführen", "mittels", "bezüglich" | "testen", "mit", "zu" |
| VOC-01 | "beinhalten", "verfügen über", "lediglich" | "enthalten", "haben", "nur" |
| VOC-02 | "über 80 %", "rund 80" | "mehr als 80 %", "ungefähr 80" |
| VOC-08 | "deployen", "einloggen", "triggern" | "bereitstellen", "anmelden", "auslösen" |
| VOC-09 | "daß", "API's", "Email" | "dass", "APIs", "E-Mail" |
| VOC-12 | "Benutzer*innen", "Blacklist" | "das Team", "wer die API verwendet", "Sperrliste" |
| VOC-13 | "z. B.", "bzw.", "ggf.", "usw." | "zum Beispiel", "oder", "wenn nötig", the full list |
| VOC-14 | "eventuell", "in 2026", "ein Problem adressieren" | "schließlich", "im Jahr 2026", "ein Problem beheben" |

An English term is correct if the project or the profession has no German word in common use: "Commit", "Pull Request", "Backup". Write it with a capital letter and an article. Use the same term in the full document (VOC-03).

## Grammar in German

| Rule | German form | Not | Write |
|---|---|---|---|
| GRM-03 | No chains with "werden" or "ist zu" | "Das Token muss erneuert werden" | "Erneuern Sie das Token" |
| GRM-04 | Active voice. Passive only if the actor is not known, without "von" | "Die Anfrage wird vom Server geprüft" | "Der Server prüft die Anfrage" |
| GRM-05 | No long participle phrase before a noun | "die vom Server an den Client gesendete Anfrage" | "die Anfrage, die der Server an den Client sendet" |
| GRM-06 | Verbs, not nouns | "zur Verfügung stellen" | "bereitstellen" |
| GRM-08 | "Muss", "kann", "darf", "darf nicht" | "sollte", "müsste" | "muss" |
| GRM-10 | A comma and "dass" | "Stellen Sie sicher, das der Port offen ist" | "Stellen Sie sicher, dass der Port offen ist" |
| GRM-11 | Repeat the noun | "Dies ermöglicht", "der oben genannte Dienst" | "Diese Option ermöglicht", "der Importdienst" |
| SEN-07 | "Und", "aber", "oder", "deshalb", "weil", "wenn", "auch" | "des Weiteren", "somit", "nichtsdestotrotz" | "auch", "deshalb", "aber" |

Also obey these rules:

- Start a condition with "wenn", not with the verb: "Wenn der Fehler auftritt, starten Sie den Dienst neu", not "Tritt der Fehler auf, ..." (PRO-02).
- Use "weil" for a cause, not "da". Use "aber" for a contrast, not "während".
- Write headings as a German sentence: a capital letter only for the first word and the nouns.
- Use „ “ or straight quotation marks. Use one type in the full document. Do not use a dash as punctuation.
- Use "ß" and the umlauts. In Switzerland, write "ss".

These rules have no German form: contractions (SEN-05), hyphens in compound modifiers (PUN-02, see DEU-02), and the US and UK variants (VOC-09).

## Risk notices and requirement keywords

| English | German |
|---|---|
| WARNING | WARNUNG |
| CAUTION | VORSICHT |
| NOTE | HINWEIS |
| MUST, MUST NOT | MUSS, DARF NICHT |
| SHOULD, SHOULD NOT | SOLL, SOLL NICHT |
| MAY | KANN |

If the project uses the English signal words, keep them. RFC 2119 has no official German text. In specification mode, give the English keyword for each German keyword at the start of the document.

## Section names

Use the skeletons of `../document-types.md` with these names:

| English | German |
|---|---|
| Key facts, Summary, Result | Eckdaten, Zusammenfassung, Ergebnis |
| Requirements, Prerequisites | Anforderungen, Voraussetzungen |
| Installation, Usage, Configuration | Installation, Verwendung, Konfiguration |
| Purpose, Steps, Check | Zweck, Schritte, Prüfung |
| Rollback, Troubleshooting | Rollback, Fehlerbehebung |
| Context, Options, Decision, Consequences | Kontext, Optionen, Entscheidung, Folgen |
| Impact, Timeline, Cause, Resolution | Auswirkungen, Zeitlicher Ablauf, Ursache, Behebung |
| Actions, Owner, Due date, Status | Maßnahmen, Zuständig, Frist, Status |
| Breaking changes, New features, Fixed problems | Inkompatible Änderungen, Neue Funktionen, Behobene Probleme |
| Not done or not verified, Limits | Nicht erledigt oder nicht geprüft, Einschränkungen |
| Open questions, Risks | Offene Fragen, Risiken |
| None, Not known, Not measured | Keine, Nicht bekannt, Nicht gemessen |

## Example

- Not: "Es ist zu beachten, dass zur Gewährleistung der Sicherheit eine regelmäßige Erneuerung des vom Agenten verwendeten Tokens durchzuführen ist."
- Write: "Erneuern Sie das Token des Agenten alle 90 Tage. Wenn das Token abläuft, kann der Agent keine Daten senden."

The value "90 Tage" must come from the source. Do not invent a value to make a sentence concrete.
