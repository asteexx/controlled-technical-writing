# Lexicons

The lexicons are the word lists of the skill. The linter (`scripts/lint_text.py`) reads them. The script `scripts/build_references.py` makes the reference tables for the agent from them:

- `words.json` and `grammar.json` make `references/word-replacements.md`.
- `slop.json` makes `references/slop-lexicon.md`.
- The files in `lexicons/es/` make the tables for Spanish in `references/es/`, and the files in `lexicons/de/` make the tables for German in `references/de/`. No native speaker validated these files. Comments are welcome (`README.md` of the skill, section "Status of Spanish and German").

Do not edit the generated reference files. Edit the JSON files, then run:

```
python scripts/build_references.py
```

## Files

| File | Content |
|---|---|
| `words.json` | Plain words, restricted meanings, part-of-speech changes, slang and jargon, multi-word verbs, nominalizations |
| `grammar.json` | Modal verbs, connectors, Latin abbreviations, contractions, "that" after verbs, unclear pronouns, instruction fillers, inclusive language |
| `slop.json` | Word and phrase lists of the anti-slop categories |
| `spelling.json` | US and UK spelling pairs |
| `es/words.json`, `es/grammar.json`, `es/slop.json` | The same lists for Spanish, with lists for false friends and anglicisms. The linter uses them for Spanish documents, not the English lists. |
| `es/abbreviations.json` | More abbreviations for Spanish documents. The linter adds them to the English list. |
| `de/words.json`, `de/grammar.json`, `de/slop.json`, `de/abbreviations.json` | The same files for German, with a list for compounds (DEU-02) in `de/grammar.json` |
| `abbreviations.json` | Well-known abbreviations that need no definition, and uppercase words that are not abbreviations |

## Format

Each list file has this structure:

```json
{
  "schema_version": 1,
  "lists": [
    {
      "id": "plain_words",
      "title": "Plain words",
      "rule": "VOC-01",
      "description": "One or two sentences for the agent.",
      "severity": "warning",
      "entries": [ ]
    }
  ]
}
```

List fields:

| Field | Required | Meaning |
|---|---|---|
| `id` | Yes | Unique ID of the list |
| `title` | Yes | Heading in the generated reference |
| `rule` | Yes | Rule ID or anti-slop category ID |
| `description` | Yes | Short instruction for the agent |
| `severity` | Yes | Default severity of the entries: `error`, `warning`, `review` (no linter check, the agent checks it during review), or `allow` (a list of permitted terms) |
| `modes` | No | Modes in which the list applies: `standard`, `specification`. Default: both |
| `profiles` | No | Profiles in which the list applies: `standard`, `strict`. Default: both |
| `case_sensitive` | No | Default: `false` |

Entry fields:

| Field | Required | Meaning |
|---|---|---|
| `term` | One of `term` or `pattern` | Word or phrase, lowercase. The linter matches whole words. |
| `pattern` | One of `term` or `pattern` | Python regular expression |
| `display` | Yes, with `pattern` | Readable form of the pattern for the reference table |
| `inflect` | No | `verb` or `noun`. The linter also matches the regular forms (`-s`, `-es`, `-ed`, `-ing`, `-ies`). For Spanish also `adj`. The Spanish forms come from `scripts/ctw/languages/spanish.py`: regular verbs, plural, and gender, only for the first word of the term. For German also `adj`, and only for the last word of the term. |
| `forms` | No | More forms of the term, for example of an irregular Spanish verb |
| `exclude_forms` | No | Forms that the linter does not report, because they are also another word: "potencia" for "potenciar" |
| `replace` | No | List of replacements |
| `action` | No | `replace` (default), `delete`, `rewrite`, `quantify` (give a number or a value) |
| `note` | No | Short instruction. Required if `replace` is empty. |
| `except` | No | Phrases in which the term is correct (for example, technical terms) |
| `severity` | No | Overrides the list severity |
| `strict_severity` | No | Severity in the strict profile. Default: the severity of the standard profile |
| `profiles` | No | Profiles in which the entry applies. Default: both |
| `source` | Yes | Source codes, see below |

Each entry must have a replacement (`replace`) or an instruction (`note`). The build script stops with an error if an entry has neither. Entries of `allow` and `review` lists need only a `note`.

Spelling lists (`"type": "spelling_pairs"`) use different entry fields:

| Field | Required | Meaning |
|---|---|---|
| `us` | Yes | US form, for the reference table |
| `uk` | Yes | UK form, for the reference table |
| `inflect` | One of `inflect` or the two form lists | `verb` or `noun`. The linter makes the regular forms of both variants. |
| `us_forms`, `uk_forms` | One of `inflect` or the two form lists | Exact forms to match. Use them for irregular forms and when a form is the same in both variants. |
| `source` | Yes | Source codes |

## Source codes

| Code | Source | Licence |
|---|---|---|
| FPL | US Federal Plain Language Guidelines, "Use simple words and phrases" (GSA archive) | Public domain, CC0 1.0 |
| GOV | GOV.UK A to Z style guide, "Words to avoid" | Open Government Licence v3.0 |
| GDS | Google developer documentation style guide | CC BY 4.0 |
| MSG | Microsoft Writing Style Guide | All rights reserved. Ideas only. |
| RHS | Red Hat Supplementary Style Guide | CC BY-SA 4.0. Ideas only. |
| GLD | GitLab documentation style guide | CC BY-SA 4.0. Ideas only. |
| RFC | RFC 2119 and RFC 8174 | IETF Trust Legal Provisions. Keywords only. |
| UPG | Project writing guideline that the user gave (not public) | Ideas only. |
| KBK | Kobak and others, excess vocabulary of LLM-assisted writing (2025) | CC BY-SA 4.0. Single words only. |
| RSH | Reinhart and others, "Do LLMs write like humans?" (2025) | CC BY-NC-ND 4.0. Cited only. |
| WAI | Wikipedia: Signs of AI writing | CC BY-SA 4.0. Ideas only. |
| GST | gstack, commit 8143a91 | MIT. Ideas and single words only. |
| UNS | pstack unslop, through the word lists of gstack | MIT. Single words only. |
| ASL | Guía panhispánica de lenguaje claro y accesible (RAE and ASALE, 2024) | All rights reserved. Ideas and single words only. |
| MSE | Microsoft Spanish (Spain) Localization Style Guide | All rights reserved. Ideas only. |
| BVA | Bundesverwaltungsamt, Arbeitshandbuch Bürgernahe Verwaltungssprache (2002) | All rights reserved. Ideas and single words only. |
| MGE | Microsoft German Localization Style Guide | All rights reserved. Ideas only. |
| OWN | Own analysis | - |

The replacements are own choices. They follow the rules of the skill (no multi-word verbs, no contractions, no "should" or "may"). Thus a replacement can be different from the replacement in the source.

Full source details and attribution statements: `SOURCES.md`.

## Project extensions

A project sets its rules in `.controlled-writing.json`. The linter uses the nearest such file in the directory of the document or in a parent directory. It stops the search at the root of the repository (the directory that contains `.git`). The option `--config PATH` selects a file directly. Example: `assets/controlled-writing.example.json`.

| Key | Default | Meaning |
|---|---|---|
| `language` | `null` (automatic) | Language of the documents: `"en"`, `"es"`, or `"de"`. The comment `<!-- ctw-language: es -->` in a document overrides it. |
| `variant` | `"en-US"` | Spelling variant of English documents: `"en-US"` or `"en-GB"` |
| `profile` | `"standard"` | `"standard"`: 25 and 30 words, relaxed grammar rules. `"strict"`: 20 and 25 words, all rules. For Spanish: 28 and 33, 22 and 28. German has the English limits. The option `--profile` overrides it. |
| `mode` | `null` (standard) | Default mode: `"standard"` or `"specification"` |
| `permitted_abbreviations` | `null` | A list of permitted abbreviations. If it is set, the linter reports all other abbreviations as errors, and the list of well-known abbreviations does not apply. |
| `extra_abbreviations` | `[]` | Abbreviations that need no definition in this project, in addition to the well-known list |
| `identifier_pattern` | `null` | Regular expression for internal identifiers (VOC-15) |
| `forbidden_synonyms` | `{}` | Glossary term and its forbidden synonyms (VOC-03) |
| `lists` | `[]` | More word lists, in the format of this file |
| `disable` | `[]` | Rule IDs that the linter does not report |
| `bold_in_sentence` | `"warning"` | Severity of bold text inside a sentence: `"error"`, `"warning"`, or `"off"` |
| `heading_case` | `"sentence"` | `"sentence"` reports title-case headings. `"title"` or `"any"` turns the check off. |
| `exclude` | `[]` | Glob patterns of files that the linter does not check, relative to the directory of the configuration file. `*` matches in one folder, `**` matches in all subfolders. A pattern without `/` matches a file name at any depth. A pattern that starts with `!` includes a file again. The last pattern that matches decides. |

The linter stops with exit code 2 if the file has an unknown key or a value that is not correct.

## Tests

Run the tests from the skill directory after each change of a lexicon or of the linter:

```
python -m unittest discover -s tests
```

The tests check these items:

- The skill files have no linter errors.
- The generated references are current.
- The examples in `references/examples.md` give the expected results.
- The Mermaid check, the fact check (`scripts/check_facts.py`), and the project setup (`scripts/init_project.py`) work as specified.
