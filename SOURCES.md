# Sources

The rules, word lists, and examples of this skill are written in own words. The skill copies no text from the sources below. Each source supports ideas, or gives single words for a word list.

## Sources and licences

| Code | Source | Licence | Use in this skill |
|---|---|---|---|
| FPL | US Federal Plain Language Guidelines, "Use simple words and phrases". https://github.com/GSA/plainlanguage.gov (archive), https://digital.gov/guides/plain-language/ (current) | Public domain in the US, CC0 1.0 worldwide | Words to replace in `lexicons/words.json`. The replacements are own choices. |
| GOV | GOV.UK, Writing to GOV.UK standards, A to Z style guide, "Words to avoid". https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/ | Open Government Licence v3.0 | Words to replace in `lexicons/words.json` and `lexicons/slop.json`. Ideas for the rules. |
| GDS | Google developer documentation style guide. https://developers.google.com/style | CC BY 4.0 | Ideas for the rules |
| MSG | Microsoft Writing Style Guide. https://learn.microsoft.com/en-us/style-guide/welcome/ | All rights reserved | Ideas only |
| RHS | Red Hat Supplementary Style Guide. https://redhat-documentation.github.io/supplementary-style-guide/ | CC BY-SA 4.0 | Ideas only |
| GLD | GitLab documentation style guide. https://docs.gitlab.com/development/documentation/styleguide/ | CC BY-SA 4.0 | Ideas only |
| RFC | RFC 2119 and RFC 8174. https://www.rfc-editor.org/rfc/rfc2119, https://www.rfc-editor.org/rfc/rfc8174 | IETF Trust Legal Provisions | Requirement keywords and their meanings |
| KBK | Kobak and others, "Delving into LLM-assisted writing in biomedical publications through excess vocabulary", Science Advances, 2025. https://arxiv.org/abs/2406.07016 | CC BY-SA 4.0 | Single words for `lexicons/slop.json` |
| RSH | Reinhart and others, "Do LLMs write like humans?", PNAS, 2025. https://arxiv.org/abs/2410.16107 | CC BY-NC-ND 4.0 | Cited for the frequency of participial clauses and nominalizations |
| WAI | Wikipedia: Signs of AI writing. https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing | CC BY-SA 4.0 | Ideas for the anti-slop categories |
| GST | gstack by Garry Tan, commit 8143a91. https://github.com/garrytan/gstack | MIT | Ideas for the checks, the document types, the behavior rules, and the evaluation. Single words for `lexicons/slop.json`. |
| ILT | Jay Alammar, "The Illustrated Transformer". https://jalammar.github.io/illustrated-transformer/ | CC BY-NC-SA 4.0 | Ideas only: show the data between the steps (AID-08) |
| BEA | Anthropic, "Building effective agents". https://www.anthropic.com/engineering/building-effective-agents | All rights reserved | Ideas only: a loop with labels in a process diagram (AID-08) |
| GHA | GitHub Docs, "Understanding GitHub Actions". https://docs.github.com/en/actions/get-started/understand-github-actions | CC BY 4.0 | Ideas only: cards with a title and content (AID-08) |
| SFD | Salesforce Architects, "Salesforce Diagrams Framework". https://architect.salesforce.com/diagrams/framework/overview | All rights reserved | Ideas only: one message for each diagram, numbers for the steps (AID-08) |
| SPL | Splunk Style Guide, "Diagrams". https://help.splunk.com/en/splunk-style-guide/images/diagrams | All rights reserved | Ideas only: a meaning never depends on the color alone (AID-08) |
| UNS | pstack unslop by Lauren Tan, through the word lists of gstack (`lib/prose-lint.ts`). https://github.com/garrytan/gstack/blob/8143a91/NOTICE.md | MIT | Single words for `lexicons/slop.json` and `lexicons/words.json` |
| ASL | Real Academia Española and Asociación de Academias de la Lengua Española, "Guía panhispánica de lenguaje claro y accesible", 2024. https://www.asale.org/sites/default/files/2025-10/Gu%C3%ADa%20panhisp%C3%A1nica%20de%20lenguaje%20claro%20y%20accesible.pdf | All rights reserved | Ideas for the Spanish rules, and single words for `lexicons/es/`. The examples are own examples. |
| MSE | Microsoft Spanish (Spain) Localization Style Guide. https://download.microsoft.com/download/9/a/1/9a19beca-597c-417b-a2c2-0f1ea5a1e6c3/spa-esp-StyleGuide.pdf | All rights reserved | Ideas only: "asegurarse de que", sentence case, quotation marks |
| RAE | Real Academia Española, "Ortografía de la lengua española" and "Diccionario panhispánico de dudas", numbers. https://www.rae.es/dpd/números | All rights reserved | Ideas only: separators in numbers (ESP-03). Read as a summary of a web search, not as the full page. |
| BVA | Bundesverwaltungsamt, "Arbeitshandbuch Bürgernahe Verwaltungssprache", 4th edition, 2002. https://www.ruhr-uni-bochum.de/vt/arbeitshandbuchBVamt.doc | All rights reserved | Ideas for the German rules (verbs, passive voice, participles, compounds), and single words for `lexicons/de/`. The examples are own examples. |
| MGE | Microsoft German Localization Style Guide. https://aka.ms/german-styleguide | All rights reserved | Ideas only: hyphens in compounds, separators in numbers, quotation marks, the spelling rules of 2024 |
| DUD | Duden, "Zahlen und Ziffern". https://www.duden.de/sprachwissen/rechtschreibregeln/zahlen-und-ziffern | All rights reserved | Ideas only: a space between the thousands from five digits (DEU-03) |
| RFG | "2119de" by Jean-Louis Fuchs, an interpretation of RFC 2119 for German. https://github.com/adfinis/2119 | No license in the repository | Requirement keywords: MUSS, DARF NICHT, SOLL, KANN |
| RDR | Rat für deutsche Rechtschreibung, statements of 2023 about signs inside words. https://www.rechtschreibrat.com | All rights reserved | Ideas only: gender signs (VOC-12). Read as a summary of a web search, not as the full text. |

The sentence limits for Spanish come from a measurement of six pages in both languages, read on 2026-12-31. Three pages are from the Kubernetes documentation (CC BY 4.0), and three pages are from MDN Web Docs (CC BY-SA 2.5). The skill has no text from these pages.

The sentence limits for German come from a measurement of 15 pages of the Kubernetes documentation (CC BY 4.0) in both languages, read on 2027-01-01. The mean sentence has 14.9 words in German and 15.0 words in English. 9 % of the German sentences and 11 % of the English sentences have more than 25 words. Thus German has the English limits. The linter also ran on 37 German pages of this documentation, to find false findings.

## Attribution statements

Contains public sector information licensed under the Open Government Licence v3.0 (https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

Parts of the word lists are based on the US Federal Plain Language Guidelines (public domain, CC0 1.0). Their use does not imply endorsement by the authors.

## No affiliation

This skill is not affiliated with, endorsed by, or approved by any author or owner of the sources above.
