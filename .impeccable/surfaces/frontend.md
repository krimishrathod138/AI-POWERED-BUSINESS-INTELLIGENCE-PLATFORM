---
version: 1
slug: "frontend"
primary_target: "frontend"
related_targets: []
---

# InsightIQ app frontend

Scope: whole web app (public landing, auth, and every signed-in page). Mode: Operate. Audience and job: see PRODUCT.md. Constraints: keep features, wording, logo, name, WCAG AA, light and dark themes.

## Direction contract

**THESIS:** Every screen reads like a page of an annual report: one stated figure at the top, the working beneath it, and notes that say exactly where each number came from. It refuses the SaaS default of identical white cards with floating numbers and a blue primary button.

**OWN-WORLD:** Cool paper ground (#F4F5F1), green-black ink (#18211C), and a deep green rail (#0E3B2E) used for wayfinding inside the app; on the public landing hero and the auth brand panel the same green is the field the paper specimen sits on, and nowhere else. A vermilion note key (#B4441C) marks a figure that has a note, and amber (#C98A12) is used only for data-quality caveats. Panels are separated by hairline rules and a 1px ink rule under section heads. There are no shadows or rounded cards; the radius is 4px at most. Small uppercase tracked labels; Libre Franklin throughout with tabular numerals. The dark theme is a night edition of the same palette, with deep green-black paper and the same accents re-stepped for contrast.

**STORY:** A finance user opens the dashboard and sees the period total and what changed. Next they see which categories drive it and which items need attention. Each figure's note says how it was computed and what data was skipped. They then generate a report, ask the AI analyst, or fix a data-quality problem.

**FIRST VIEWPORT:** On the dashboard at 1440x900 there are three columns:
- Left: the green rail at 232px.
- Centre: the page title with the dataset and period in the line beneath it (no kicker), a monumental 84px headline figure with a note key, and a trend line of the actual months (forecasts appear on the Predictive Analytics page, always dashed and labelled as estimates). Below that, a four-cell hairline KPI strip, then a category table and an attention table.
- Right: a 288px Notes margin on its own sheet ground. Below xl the Notes sit directly under the KPI strip, so a key and its note stay close. Sections below the fold are unboxed: title over an ink rule, ending in a source line.
The primary action, "Generate report", is top right as a solid ink button.

**FORM:** Swiss annual report, ordered list position 3, seed:4c068d94393c8556. Signature interaction: hovering or focusing a note key highlights its note in the margin, and the reverse.

**FINISH:** "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"
