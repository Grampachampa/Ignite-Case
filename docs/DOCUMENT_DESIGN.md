# Draft Document Design

Applies to every rendering of a `Draft`: the in-app preview, the PDF and the Word export.
Goal: a document a consultant can read in one pass, with review information that is
present but out of the way, and a clean copy that is close to submission-ready.

## Principles (and where they come from)

- **Hierarchy from space and weight, not size alone** (Butterick, *Practical Typography*:
  headings should be distinguished with bold and spacing, rarely more than a few points
  larger than body text). More space *above* a heading than below it, so the heading
  visually belongs to its content.
- **Readable measure and leading** (Butterick): body line length about 60–75 characters,
  line spacing ~1.45, body 10.5–11 pt in print.
- **Contrast between heading and body faces**: sans-serif headings, serif body text. Makes
  section starts findable while scanning (NN/g: users scan headings in an F-pattern).
- **Annotations in the margin, not in the text flow** (Tufte-style sidenotes): review
  metadata sits beside the section it refers to, so the main column reads as the document.
- **Front-load, cut filler** (GOV.UK content design): no helper sentences under headings,
  no repeated labels, one-line disclaimer.
- **Colour means status only**: text is near-black/grey; the only colours are the
  confidence/verdict markers in review mode.

## Two modes

| | Review copy (default) | Clean copy |
|---|---|---|
| Content sections | yes | yes |
| Margin notes (confidence + reason) | yes | no |
| "R&D character uncertain" callout | yes | no |
| Cost warnings / scenario incl. unconfirmed estimates | yes (margin) | no — confirmed figures only |
| Review appendix: eligibility, consultant notes, input data | yes | no |
| Disclaimer | footer line | footer line |

Export filenames carry the mode: `..._review.pdf`, `..._clean.docx`.

## Layout

- **Page (PDF)**: A4. Review copy: 174 mm text block = main column ~122 mm + 8 mm gutter +
  44 mm note column. Clean copy: single column, 150 mm, centred.
- **Header block**: small uppercase label ("BSFZ application draft" / "Preliminary
  assessment"), the project title as H1, then one muted metadata line:
  `Company · Claim year · Date`. No boxes.
- **Footer** (every page): `Draft prepared with AI assistance — not tax advice · Page X of Y`.
- **Sections**: numbered H2 (`1  Project summary`), sans-serif semibold ~13 pt,
  ~20 pt space above, ~6 pt below, a hairline rule above each section except the first.
- **Body**: serif, ~10.5 pt / 1.45. Paragraphs separated by space, not indentation.
- **Tables**: no vertical rules, hairline horizontal rules, small bold header row,
  numbers right-aligned with tabular figures. Totals row bold with a rule above.
- **Formula / footnotes**: small muted text directly under the table.

## Margin notes (review copy)

One element per scored section, aligned with the section heading:
a small coloured dot + level word ("Needs review") and the reason in ~8.5 pt muted text,
max ~3 lines. Colours: strong = green, needs_review = amber, weak = red.
Other review-only remarks about a section (e.g. "Excludes 2 unconfirmed AI estimates:
contractor costs, depreciation — scenario: EUR 245,000") also go into that section's
margin note, below the confidence line.

- **In-app preview**: same margin column on wide screens; below ~1100 px the note
  collapses to a single compact line under the heading.
- **Word**: margin notes become real Word comments anchored on the section heading
  (author "FZulG Assistant"), e.g. `Needs review — Hypotheses could be stated more precisely.`

## Document kinds

**Claim draft** (`kind == "claim"`):
1. Project summary
2. Statement of technical uncertainty
3. Proposed R&D activities (work-package table; if empty: one sentence "No qualifying activities identified.")
4. Eligible costs and indicative tax credit (confirmed figures)
— Review appendix (review copy only, starts on a new page, titled "Internal review — not part
of the application"): eligibility assessment, consultant notes (warnings first), input data (each
field with its source, verified quote and estimate or conversion note).

If `eligibility.genuine_rd == "unsure"`, the review copy shows one callout under the header:
"R&D character uncertain — the facts are too thin to judge whether this is R&D. See review notes."

**Assessment memo** (`kind == "assessment"`, not eligible): titled "Preliminary assessment".
1. Project summary
2. Assessment — `assessment.why_not_rd` (plus the eligibility reasoning if the company is not
   registered in Germany)
3. What could change the assessment — bullet list (`assessment.what_would_change`)
— Review appendix as above (consultant notes, input data). No activities, no costs.
