# Story, evidence, and template-native layout

Use this reference for a long paper, a tight slide limit, Chinese slides, or a figure-heavy result section.

## 1. Build the argument before the pages

A paper report answers a research question with selected evidence; it does not reproduce the section sequence. Establish four items before allocating slides:

- `question`: the specific question the paper addresses;
- `main_claim`: the strongest conclusion supported by the reported experiments;
- `key_evidence`: the figures/tables on which that conclusion depends;
- `boundary`: datasets, configurations, assumptions, and unresolved conditions that limit the claim.

A typical 8–10 page sequence is cover → background/gap → method → two or three result pages → discussion/limitation → conclusion → closing. Merge background and gap for a shorter deck. Add agenda/section pages only when the count and workorder justify them. Never remove a primary result or its evaluation condition merely to retain a divider.

Assign the workorder's `instruction` number to the slide that actually satisfies it. If a total duration is given, allocate seconds to every page and reserve the largest share for primary results.

## 2. Page-level scientific expression

**Titles state takeaways.** “Verification improves accuracy under the evaluated benchmark” carries more information than “Results”. Keep the dataset or configuration qualifier in the title, key, or callout when omitting it would broaden the claim. Before rendering, remove all other content mentally and read the ordered titles as a **ghost deck**: they should reconstruct the research question, method, primary results, boundary, and conclusion without a generic section-label gap. A result exhibit also needs an interpretive key or note explaining why it matters; the title alone is not a substitute for reading the data.

**The key band adds interpretation.** It should not repeat the title. Use it for the mechanism, comparison, or evidence condition that makes the title meaningful.

**Bullets are concise evidence statements.** Normally use at most three, each tied to a locator. Avoid repeating the title and key. Move methodological detail and caveats that do not fit into speaker notes or another authorized page. Newly authored bullet text has a 14 pt autofit floor, titles a 20 pt floor, and native-table text a 10 pt floor; persistent overflow or an inherited smaller style must remain visible for review rather than being shrunk indefinitely.

**Cards express parallel categories.** Use 2–4 titled cards for gaps, design choices, comparisons, or limitations. Method `steps` express ordered operations. Additional content becomes complete native bullets and is reported if crowded; it is not silently truncated.

**Conclusions answer the opening question.** Use source-backed `takeaways` and one `boundary`. Do not introduce a new dataset, result, or recommendation that was not established earlier.

## 3. Results and evidence scope

Every primary quantitative result needs:

- its baseline or comparator;
- the evaluation dataset and relevant configuration;
- units and metric direction when ambiguity is possible;
- a locator to the source text, figure, caption, or data table.

Development-set ablations support statements about that development setting, not independent test performance. A table excerpt must be labelled `excerpt` or `节选`. If the source reports conflicting values, preserve the conflict in `uncertainty` and state which source object supports the slide; do not silently average or choose a convenient value.

Derived arithmetic must be labelled as derived and supported by its input values and locator. An unsupported number is not made acceptable by an automatic exemption.

## 4. Figures and tables

Use an extracted figure only when it contributes evidence. Keep the original image, aspect ratio, axes, legends, label, and source page. Do not redraw from pixels or invent a replacement curve.

- A tall architecture figure usually works best beside two or three concise interpretation points.
- A dense multi-panel figure can occupy a dedicated page, or be cited on separate pages with panel-specific captions when authorized by the page count.
- Two related figures can use `figures` for a two-column native grid. Each requires its own caption and source. More than two figures receive additional rows and require explicit readability review.
- Do not combine a multi-figure grid with a table on the same page.
- A blank/near-blank or missing extracted image is not a valid exhibit. Use a different verified figure or source-backed text/table and record the gap.

Native tables are preferred for exact values and multi-column ablations. Keep units in headers, use a meaningful row order, and keep the number of rows readable. The builder reports truncation; review it rather than implying that omitted rows do not exist.

## 5. Template authority and geometry

The supplied PPTX controls slide size, master, layout, theme, and placeholder inheritance. Prefer automatic layout selection. Use a global layout index or `M<n>:name` only when the inspected template justifies it.

Before planning, actually open `work/layout-gallery.png` when available. Its cards are **structural wireframes, not Office-rendered template slides**: they use the inspect profile's real slide/placeholder EMU geometry, global indices, master-qualified selectors and theme colours to make slot structure visible. Check `work/layout-gallery.json` for availability, exact labels and pixel-to-EMU mappings; if Pillow/drawing fails, use the textual profile and recorded reason instead. Treat the gallery as one content-fit selection input, not an automatic aesthetic score or a demand for meaningless layout diversity. It is a work artifact, never formal slide content or scientific evidence.

The renderer may move or resize slide-level placeholders to fit content, but it must not replace the master/theme or detach placeholders from the actual layout. Each final slide is checked against its own layout part, not merely the first master. Gallery inspection does not replace verification of actual slide→layout→master relationships or the exported montage/full-size previews.

Picture placeholders are resized to the aspect-fitted image rectangle before insertion. Filled picture and table placeholders must not be removed during empty-placeholder cleanup. Visible shapes with zero width or height are hard failures because inherited geometry can otherwise be lost during mutation.

Inspect `template_map.json` for actual layout/master parts, native placeholder bindings, fallbacks, autofit, and warnings. A visually acceptable preview does not override a broken inheritance report.

## 6. Chinese typography and readability

Match the workorder language. Preserve method names, symbols, and units in their original form. Use Chinese full-width punctuation in prose and half-width notation for numeric units.

As planning guidance, keep Chinese titles near 28 characters and claim bands near 40 characters; actual fit depends on template geometry. Avoid one-character orphan lines and dense clause stacks. Do not name fonts in `deck.json`; theme and rendering determine font availability and substitutions.

The builder may shrink text and records the autofit event. Treat shrinkage as a signal to remove repetition, shorten prose, or rebalance the exhibit. Overflow at the minimum size remains a warning/failure, not successful compression.

## 7. Speaker notes

New speaker notes are a talk track, not a second copy of the slide or an evidence dump. Cover three functions:

1. explain the takeaway in speakable language;
2. direct attention to the relevant figure feature, row, or comparison;
3. motivate the transition or state the final evidence boundary.

Keep evidence quotations and IDs in `claim_source_map.json`. In edit/adapt, source notes are preserved unless their modification is authorized; an existing evidence block in a source deck is therefore not treated as newly generated talk content.

## 8. Final visual and structural review

Inspect the montage and primary result pages for empty content, clipped text, tiny figures, cropped axes, unreadable tables, missing captions, and orphaned words. Then verify:

- exact slide count and workorder coverage;
- all planned figures/tables present with correct source identity;
- numeric audit and evidence map;
- template/master/layout and placeholder inheritance;
- PDF text fidelity and visible-shape geometry;
- `result.json.status`, exceptions, and human-review items.

A clean preview alone is not a completed review.
