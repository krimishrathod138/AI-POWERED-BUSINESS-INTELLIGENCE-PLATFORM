---
name: InsightIQ
description: AI business intelligence that reads like an annual report; every figure traceable to its basis.
colors:
  paper: "#F4F5F1"
  sheet: "#FBFBF8"
  sheet-recessed: "#ECEFE8"
  hairline: "#D3D8CF"
  ink: "#18211C"
  ink-muted: "#535C56"
  rail-green: "#0E3B2E"
  rail-active: "#E7EEE9"
  rail-label: "#A9C4B8"
  ledger-green: "#1F6149"
  focus-green: "#2D7A5D"
  series-green: "#1F8A63"
  note-vermilion: "#B4441C"
  caveat-amber: "#B07A0E"
  caveat-amber-text: "#6B470B"
  caveat-amber-wash: "#FBF4E3"
  gain-green: "#176D4E"
  loss-red: "#B23A2E"
  neutral-other: "#9AA39C"
  paper-night: "#0C1310"
  sheet-night: "#131D19"
  sheet-recessed-night: "#1A2621"
  hairline-night: "#2C3A33"
  ink-night: "#E4EAE5"
  ink-muted-night: "#9AA8A0"
  rail-green-night: "#0C2E24"
  ledger-green-night: "#7BB597"
  series-green-night: "#2BA676"
  note-vermilion-night: "#E8805A"
  caveat-amber-night: "#E2AC42"
  caveat-amber-text-night: "#E0B451"
typography:
  display:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "84px"
    fontWeight: 600
    lineHeight: 0.9
    letterSpacing: "-0.04em"
    fontFeature: "\"tnum\" 1"
  hero:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "56px"
    fontWeight: 600
    lineHeight: 1.02
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "30px"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.02em"
  figure:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "26px"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.02em"
    fontFeature: "\"tnum\" 1"
  title:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "15px"
    fontWeight: 600
    lineHeight: 1.4
  body:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.43
    fontFeature: "\"tnum\" 1"
  note:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "12.5px"
    fontWeight: 400
    lineHeight: 1.625
  source:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "11.5px"
    fontWeight: 400
    lineHeight: 1.4
  caption:
    fontFamily: "Libre Franklin, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "11px"
    fontWeight: 600
    lineHeight: 1.4
    letterSpacing: "0.12em"
rounded:
  sheet: "2px"
  control: "3px"
  max: "4px"
spacing:
  hairline: "1px"
  xs: "8px"
  sm: "12px"
  md: "20px"
  lg: "24px"
  xl: "40px"
  section: "48px"
  page-x: "32px"
  rail: "232px"
  rail-collapsed: "72px"
  notes-margin: "288px"
  top-bar: "64px"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    rounded: "{rounded.control}"
    padding: "8px 14px"
  button-secondary:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "8px 14px"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.ink-muted}"
    rounded: "{rounded.control}"
    padding: "8px 14px"
  button-danger:
    backgroundColor: "{colors.loss-red}"
    textColor: "#FFFFFF"
    rounded: "{rounded.control}"
    padding: "8px 14px"
  input:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
  chip:
    typography: "{typography.caption}"
    rounded: "{rounded.sheet}"
    padding: "2px 6px"
  card:
    backgroundColor: "{colors.sheet}"
    rounded: "{rounded.sheet}"
    padding: "{spacing.md}"
  notes-margin:
    backgroundColor: "{colors.sheet}"
    width: "{spacing.notes-margin}"
    padding: "16px 20px 8px"
  note-key:
    textColor: "{colors.note-vermilion}"
    rounded: "{rounded.sheet}"
    padding: "0 2px"
  note-key-active:
    backgroundColor: "{colors.note-vermilion}"
    textColor: "{colors.sheet}"
  kpi-figure:
    typography: "{typography.figure}"
    textColor: "{colors.ink}"
  rail:
    backgroundColor: "{colors.rail-green}"
    width: "{spacing.rail}"
  rail-item-active:
    backgroundColor: "{colors.rail-active}"
    textColor: "{colors.rail-green}"
    rounded: "{rounded.control}"
    padding: "7px 12px"
  caveat-badge:
    backgroundColor: "{colors.caveat-amber-wash}"
    textColor: "{colors.caveat-amber-text}"
    rounded: "{rounded.sheet}"
---

# Design System: InsightIQ

## Overview

**Creative North Star: "The Annual Report"**

Every screen is set like a page of a printed annual report: one stated figure at the top, the working beneath it, and numbered notes that say exactly where each number came from. The page is cool paper with green-black ink; structure comes from rules, not boxes. A one-pixel ink rule sits under every section head, hairlines divide rows and cells, and sections below the headline are unboxed, each closing on a source line the way a printed exhibit does.

Colour is spent sparingly and by office. A deep green rail carries wayfinding inside the app and becomes the field the paper specimen sits on at the landing hero and the auth brand panel. Vermilion is the note key and nothing else. Amber marks data-quality caveats. Everything else is ink, paper, and the ledger green of links and focus. The dark theme is a night edition of the same paper: deep green-black ground, the same accents re-stepped for contrast.

The system rejects the SaaS default of identical white cards with floating numbers and a blue primary button: no drop-shadowed panels, no rounded tiles, no icon badges beside titles, no kickers above headings.

**Key Characteristics:**
- One monumental figure per page (84px), with its trend and its notes beside it.
- Hairlines and ink rules instead of shadows; corners never past 4px.
- Numbered vermilion note keys linked to a Notes margin, hover or focus on either side highlighting the pair.
- Libre Franklin throughout, tabular numerals everywhere.
- Every dashboard section ends in a source line naming dataset, version and rows.
- WCAG AA in both themes; every text token clears 4.5:1 on paper, sheet and recessed sheet.

## Colors

A cool paper-and-ink palette with three reserved signal colours, each assigned one job.

### Primary
- **Rail Green** (#0E3B2E; night #0C2E24): the app's left rail, the landing header and hero field, the auth brand panel, and the avatar square. Wayfinding and brand field only.
- **Ledger Green** (#1F6149; night #7BB597): text links, input caret, focused input border; the focus ring steps to Focus Green (#2D7A5D). The interactive accent.
- **Series Green** (#1F8A63; night #2BA676): first chart series, the dashboard trend line and its end dot, ranked-share bars.

### Secondary
- **Note Vermilion** (#B4441C; night #E8805A): note keys and the numerals of the notes they point to. Nothing else.
- **Caveat Amber** (#B07A0E mark; text #6B470B on wash #FBF4E3; night mark #E2AC42, night text #E0B451): the data-quality warning glyph, quality-warning text inside notes, and caveat badges. The mark colour is a 3:1 UI mark; running text uses the darker text step.

### Neutral
- **Paper** (#F4F5F1; night #0C1310): page ground.
- **Sheet** (#FBFBF8; night #131D19): cards, the Notes margin, inputs, chart surface.
- **Recessed Sheet** (#ECEFE8; night #1A2621): skeletons, menu hover, role chip.
- **Hairline** (#D3D8CF; night #2C3A33): every row, cell and card edge.
- **Ink** (#18211C; night #E4EAE5): text, section rules, the primary button fill.
- **Muted Ink** (#535C56; night #9AA8A0): subtitles, captions, source lines, axis labels.
- **Gain Green** (#176D4E) and **Loss Red** (#B23A2E): delta direction, always paired with an arrow glyph and a signed value.
- **Other Grey** (#9AA39C): the folded "Other" bucket in charts and ranked tables.

Charts draw from a fixed, validated eight-hue categorical order (light: #1F8A63, #2F75D6, #DA6624, #7A55D8, #0E98B0, #B0702A, #D9579A, #6D9C1F; night: #2BA676, #4A8AE8, #E5733A, #9478EA, #22AFC6, #C9863C, #E46AA6, #7CA52C), a seven-step sequential green for magnitude, and a status set (good #1F8A63, warning #C98A12, serious #DA6624, critical #C2362F). Colour follows the entity, never its rank, and the palette never cycles: series past the eighth fold to Other Grey.

### Named Rules
**The One Office Rule.** Each signal colour has one job. Vermilion is only a note key. Amber is only a data-quality caveat. Rail green is only wayfinding in the app and the field under the landing hero and auth panel. Neither vermilion nor amber is ever a chart series.

**The Night Edition Rule.** Dark mode is the same paper at night, not an inverted theme: every light token has a night step, and each text token is re-checked to 4.5:1 against all three night grounds.

## Typography

**Display, Body and Label Font:** Libre Franklin (self-hosted variable, 100 to 900, latin and latin-ext subsets), falling back to system-ui, -apple-system, Segoe UI, sans-serif. A plain American grotesque with the weight of a report typeface; one family does every job, and tabular numerals ("tnum") are on at the body so every column of figures aligns.

### Hierarchy
- **Display** (600, 84px at xl, 72px at sm, 56px base; line-height 0.9; -0.04em): the headline figure only, one per page.
- **Hero** (600, 56px, 40px base; 1.02; -0.03em): the landing headline. The auth panel steps it to 34px.
- **Headline** (600, 30px, 26px base; 1.25; -0.02em): page titles, set plain with the basis line (dataset, version, period) beneath in muted 14px, measure capped at 75ch.
- **Figure** (600, 26px; -0.02em; tabular): KPI strip values.
- **Title** (600, 15px): unboxed section heads; boxed card heads step to 13.5px; modal heads 16px.
- **Body** (400, 14px, 20px leading): tables, forms, buttons.
- **Note** (400, 12.5px, 1.625): note bodies in the margin, titles in 600 ink.
- **Source** (400, 11.5px, muted): the closing source line of a section.
- **Caption** (600, 11px, uppercase, 0.12em): KPI and table-column captions and the Notes heading; form labels use 0.1em, chips 0.06em, rail group labels 10.5px at 0.14em.

**The Tabular Figures Rule.** Every number is set in tabular figures, and deltas always carry a sign and an arrow so direction never rests on colour.

## Layout

The app shell is a fixed rail (232px, collapsing to 72px, hidden below lg 1024px behind a drawer) beside a 64px top bar on paper with a hairline under it. Content sits in a 1500px max container with 32px side padding (16px on small screens) and 28px top padding.

The dashboard runs two columns at xl (1280px): the working column and a 288px Notes margin on its own sheet, sticky beside the figures. Below xl the Notes drop directly under the KPI strip so a key and its note stay close. Column gutters are 40px; unboxed sections stack at 48px; the KPI strip is a four-cell grid (two cells below lg) with 24px gaps. The headline band sets the figure beside its trend line and closes on an ink rule.

The landing page uses a 1152px container, a rail-green header and hero (64px top and 80px bottom padding) and a 1:2 grid for the feature list. Auth splits into two halves at lg, rail-green brand panel left, form right at a 384px measure.

Breakpoints are the Tailwind defaults: sm 640px, md 768px, lg 1024px, xl 1280px.

## Elevation & Depth

Flat. Panels on the page carry no shadow at all (the card shadow token is `none`); depth comes from Paper, Sheet and Recessed Sheet tones and from hairline and ink rules.

**Shadow Vocabulary**
- **pop** (`0 12px 32px -12px rgba(12,28,22,0.32), 0 2px 6px rgba(12,28,22,0.08)`): things that float over the page and dismiss: modal, account menu, toast, mobile rail drawer.
- **chart tooltip** (`0 6px 18px rgba(14,30,24,.14)`, 3px corners, ink border): ECharts tooltips.
- **specimen lift** (`0 24px 60px -28px rgba(0,0,0,.6)`): the paper report specimen lying on the rail-green field of the landing hero. That one object only.

**The Ruled Page Rule.** If it sits on the page, it is separated by a rule, not lifted by a shadow. Shadows belong only to overlays and to the paper specimen on the green field.

## Shapes

Near-square. Sheets, chips and note keys take a 2px corner; buttons, inputs and rail items 3px; nothing on the page exceeds 4px. Bar charts round only the value end (4px), heatmap cells 3px, pie segments 4px with a 2px sheet-coloured gap. The only full circles are the trend line's end dot and the upload progress track.

Rules carry the form language: a 1px ink rule under every section head, a 2px ink rule above each KPI cell, 2px ink rules framing the landing's closing band, hairlines between rows and around sheets.

## Components

### Buttons
Plain printed controls. All share 3px corners, 8px by 14px padding, 14px semibold text, a 150ms colour transition, 50% opacity when disabled, and a 2px Focus Green ring offset from the paper on keyboard focus.
- **Primary:** solid ink fill with paper text ("Generate report" top right of the dashboard); hover lightens the fill to 85%.
- **Secondary:** transparent with a 70% ink border; hover lays a 6% ink wash.
- **Ghost:** muted text, no border; hover goes to ink with a 6% wash. Icon buttons and in-section links.
- **Danger:** Loss Red fill, white text, darker red on hover.
- On rail-green fields (landing, auth) the primary becomes a Paper fill with rail-green text, hovering to white; the secondary becomes a 40% white border.

### Chips
Small tracked labels (11px, uppercase, 0.06em, 2px corners, 2px by 6px). Tones: grey (default and for warning-level severity), ledger accent, gain green, amber (caveats only), red, and a cyan used to tag dates and deterministic engines.

### Cards and Sections
- **Section (default on the dashboard):** no edge, no fill. A 15px title over a 1px ink rule, optional muted subtitle, 16px gap to the content, then a source line over a hairline.
- **Card (sheet):** Sheet fill, hairline edge, 2px corners, 20px padding; its 13.5px title sits over an 80% ink rule inset by the padding. Takes the same source line.

### KPI strip
A figure in a report strip: 2px ink rule above, caption, 26px tabular figure with an optional note key, then delta and working in 12px. No box, no icon.

### Inputs
Sheet fill, hairline border, 3px corners, 8px by 12px. Focus switches the border to Ledger Green with a 25% Focus Green halo. Labels are captions above the field; hints are 12px muted below. Errors are a red-washed bordered strip above the form with `role="alert"`.

### Navigation
The rail is Rail Green. Group labels are 10.5px tracked uppercase in Rail Label (#A9C4B8). Items are 13.5px with 16px line icons at 1.75 stroke, 75% white, hovering to white on a 7% white wash; the active item is a Rail Active (#E7EEE9) plate with rail-green semibold text. Tabs are text on a hairline baseline with a 2px ink underline for the selected tab.

### Notes (signature)
Numbered vermilion note keys are superscripts (11px bold, 17px on the headline figure) that link to the Notes margin. The margin is a Sheet panel headed by an ink-coloured caption over an ink rule; each note is a 22px numeral column in vermilion beside a semibold title and muted body, divided by hairlines. Hovering or focusing a key fills it vermilion with sheet-coloured text and washes its note at 7% vermilion; hovering the note does the reverse; clicking scrolls to and focuses the note. A data-quality note carries the amber warning glyph before its title.

### Trend line and ranked share
The trend line is a single 2px Series Green polyline of actual months over a hairline baseline, its latest point marked with a dot and labelled in the caption with the first month. Ranked share tables list the top eight rows with a 6px Series Green share bar, the remainder folded into a muted "Other (n)" row in Other Grey.

### Forecasts
Actuals are solid; the forecast is a dashed line labelled "Forecast (estimate)" with a 15% interval band; holdout predictions are dotted.

### Empty, error and loading
Empty states are centred: a 28px muted line icon, a 16px semibold title, muted text, one action. Errors use a red alert glyph with a secondary "Try again". Skeletons are Recessed Sheet blocks at 2px corners.

## Do's and Don'ts

### Do:
- **Do** put one headline figure per page in Display (84px, -0.04em) with a note key, and its basis in the Notes.
- **Do** end every dashboard section with a source line (11.5px muted over a hairline) naming dataset, version and rows.
- **Do** separate sections with a 1px ink rule under the head and rows with hairlines (#D3D8CF).
- **Do** keep corners at 2px for sheets and chips, 3px for controls, never above 4px.
- **Do** draw forecasts dashed and label them "Forecast (estimate)".
- **Do** pair every delta with an arrow and a signed value; never encode direction by colour alone.
- **Do** keep chart colour attached to the entity and fold anything past eight series into Other Grey (#9AA39C).
- **Do** check every new text colour to 4.5:1 against paper, sheet and recessed sheet in both themes; the build passes axe in both.

### Don't:
- **Don't** use amber for anything but data-quality caveats.
- **Don't** use vermilion for anything but note keys and their note numerals, and never as a chart series.
- **Don't** use rail green outside the app rail, the landing hero field and the auth brand panel.
- **Don't** put shadows on panels; shadows belong to overlays (pop) and the landing's paper specimen only.
- **Don't** set kickers or eyebrows above headings; a page title is followed by its basis line, not preceded by a label.
- **Don't** put icon tiles beside page or card titles.
- **Don't** cycle the categorical palette or reorder it by rank.
- **Don't** use a blue primary button or rounded white tiles; the primary action is solid ink.
