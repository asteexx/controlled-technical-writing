# Descriptive writing

Rules PAR-01 to PAR-04 and REF-01 to REF-03. Use them for all information text: descriptions, architecture documents, architecture decision records (ADRs), reference pages, reports, release notes, and summaries. The summary is in SKILL.md.

Information text gives facts, not instructions. Do not use the imperative in information text. If the reader must do something, write a procedure (`procedural-writing.md`).

## PAR-01 Start each paragraph with a topic sentence

The first sentence of a paragraph tells the reader its topic. The other sentences explain the topic or add to it.

- **Test.** Read only the first sentence of each paragraph. The result is a usable outline of the text.
- A topic sentence states the topic. It does not announce it. Not: "This paragraph describes the cache." Write: "The cache keeps session data for 24 hours."

## PAR-02 Write one topic per paragraph

When the topic changes, start a new paragraph. A reader who skips a paragraph must not miss a second topic in it.

## PAR-03 Keep paragraphs short

Not more than 6 sentences per paragraph. If a paragraph has more sentences, divide it at a change of subtopic. You can also move a series of items into a list.

## PAR-04 Give information in a logical order

1. Put the main point first: the result, the decision, or the purpose.
2. Then give the details, from general to specific.
3. Add one new fact in each sentence.
4. Connect each new fact to a fact that the reader already has. Repeat the key term of the previous sentence (VOC-03).

Not:

<!-- ctw-ignore-start -->
> Over the past quarter, the team investigated several options for improving query performance. After evaluating various approaches, including caching and read replicas, it was decided that adding an index would be the best solution, which reduced query time significantly.
<!-- ctw-ignore-end -->

Write:

> We added an index on `orders.customer_id`. The median query time decreased from 2 s to 300 ms. We also tested a cache and a read replica. The index gave the largest decrease for the lowest cost.

The second text gives the decision and the result first. Each sentence adds one fact. Each fact is concrete.

## Background and history

Give background only when the reader needs it to understand a decision or to do a task. Put it after the main point, not before it. Do not tell the history of a project as a story (SLP-13).

## REF-01 Keep evidence out of the sentence

When a statement needs evidence (a file, a log line, a record, a measurement, a meeting note), put the reference in a footnote or a link. Do not put file paths, timestamps, line numbers, or record IDs inside the sentence.

- Use the project format for references. In Markdown, the default is a footnote: the marker `[^1]` in the text and the footnotes at the end of the document.
- A footnote gives the location of the evidence (file path, URL, or record) and, where applicable, the time or the line.

Not:

<!-- ctw-ignore-start -->
> The deployment failed at 14:02 UTC (see `logs/deploy-2026-03-04.log`, line 812, record INC-4411).
<!-- ctw-ignore-end -->

Write:

> The deployment failed at 14:02 UTC because the database migration timed out.[^1]
>
> [^1]: `logs/deploy-2026-03-04.log`, line 812. Incident record INC-4411.

## REF-02 Keep references complete

- Each footnote marker in the text has a footnote.
- Each footnote has a marker in the text.
- Each footnote gives a location that the reader can find.

The linter reports markers without footnotes and footnotes without markers as errors.

## REF-03 Label each inference

Some documents label each statement with its confidence, for example Confirmed (read in a source), Inferred (reasoned from evidence), and Unknown. In such a document, label each statement that you add by inference, also in a rewrite.

- Not: "The errors are in three places: login, search, and export." The source says only "three places".
- Write: "The errors are in three places. The table suggests these places: login, search, and export (Inferred)."
- A summary that names items of a table is an inference if the source does not name them.
- In a diagram, show an inference with a dashed line, and say so in the legend under the diagram. Do not write the label in the edge label (AID-08).
