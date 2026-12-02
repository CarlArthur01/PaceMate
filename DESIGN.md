---
name: Pacemate
description: A night-time instrument panel for a runner's week. Calm dark surfaces, numbers that glow, and green only where it means something.
colors:
  signal-green: "#5BEFA8"
  signal-green-deep: "#2FD58A"
  signal-green-hover: "#7DF5BC"
  signal-ink: "#03140B"
  night-floor: "#070B09"
  instrument-panel: "#0F1714"
  instrument-panel-raised: "#131D19"
  drawer-well: "#0A100D"
  tooltip-slate: "#17231E"
  frost-text: "#E6EFEA"
  sage-muted: "#8A9C94"
  moss-dim: "#5F7068"
  run-blue: "#3A8AD0"
  ride-green: "#2FA572"
  strength-violet: "#9168DA"
  other-amber: "#BE8735"
  tempo-ochre: "#B58C24"
  threshold-crimson: "#CF3F5C"
  zone4-red: "#D24F3A"
  zone5-magenta: "#B5449A"
  metric-pace: "#A9C7D3"
  metric-hr: "#E08A9B"
  metric-cadence: "#C8C2A0"
  metric-power: "#C9A9D9"
  metric-elevation: "#6F8F84"
  warn-coral: "#FF9C86"
  info-sky: "#8EC2F0"
typography:
  display:
    fontFamily: "SF Pro Display, SF Pro Text, -apple-system, BlinkMacSystemFont, Inter, Segoe UI, Roboto, sans-serif"
    fontSize: "3.3rem"
    fontWeight: 400
    lineHeight: 1
    letterSpacing: "-0.035em"
  headline:
    fontFamily: "SF Pro Display, SF Pro Text, -apple-system, BlinkMacSystemFont, Inter, Segoe UI, Roboto, sans-serif"
    fontSize: "2.7rem"
    fontWeight: 500
    lineHeight: 1.08
    letterSpacing: "-0.03em"
  title:
    fontFamily: "SF Pro Display, SF Pro Text, -apple-system, BlinkMacSystemFont, Inter, Segoe UI, Roboto, sans-serif"
    fontSize: "1.45rem"
    fontWeight: 500
    lineHeight: 1.08
    letterSpacing: "-0.02em"
  title-small:
    fontFamily: "SF Pro Display, SF Pro Text, -apple-system, BlinkMacSystemFont, Inter, Segoe UI, Roboto, sans-serif"
    fontSize: "1.06rem"
    fontWeight: 600
    lineHeight: 1.08
    letterSpacing: "-0.01em"
  metric:
    fontFamily: "SF Pro Display, SF Pro Text, -apple-system, BlinkMacSystemFont, Inter, Segoe UI, Roboto, sans-serif"
    fontSize: "2.1rem"
    fontWeight: 400
    lineHeight: 1.05
    letterSpacing: "-0.03em"
    fontFeature: "tnum"
  body:
    fontFamily: "SF Pro Display, SF Pro Text, -apple-system, BlinkMacSystemFont, Inter, Segoe UI, Roboto, sans-serif"
    fontSize: "15.5px"
    fontWeight: 400
    lineHeight: 1.55
    fontFeature: "tnum"
  label:
    fontFamily: "SF Pro Display, SF Pro Text, -apple-system, BlinkMacSystemFont, Inter, Segoe UI, Roboto, sans-serif"
    fontSize: "0.84rem"
    fontWeight: 600
    lineHeight: 1.3
rounded:
  xs: "6px"
  sm: "9px"
  md: "10px"
  lg: "14px"
  xl: "18px"
  hero: "22px"
  pill: "99px"
spacing:
  xs: "6px"
  sm: "10px"
  md: "16px"
  lg: "24px"
  xl: "28px"
  section: "40px"
components:
  button-primary:
    backgroundColor: "{colors.signal-green}"
    textColor: "{colors.signal-ink}"
    rounded: "{rounded.md}"
    padding: "9px 16px"
  button-primary-hover:
    backgroundColor: "{colors.signal-green-hover}"
    textColor: "{colors.signal-ink}"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.frost-text}"
    rounded: "{rounded.md}"
    padding: "9px 16px"
  button-quiet:
    backgroundColor: "transparent"
    textColor: "{colors.sage-muted}"
    rounded: "{rounded.md}"
    padding: "6px 8px"
  input:
    textColor: "{colors.frost-text}"
    rounded: "{rounded.md}"
    padding: "9px 11px"
  card:
    backgroundColor: "{colors.instrument-panel}"
    rounded: "{rounded.xl}"
    padding: "22px 24px"
  chip:
    textColor: "{colors.frost-text}"
    rounded: "{rounded.sm}"
    padding: "5px 11px"
  nav-item:
    textColor: "{colors.sage-muted}"
    rounded: "{rounded.sm}"
    padding: "7px 15px"
  nav-item-active:
    textColor: "{colors.signal-green}"
    rounded: "{rounded.sm}"
    padding: "7px 15px"
  session-block:
    textColor: "{colors.frost-text}"
    rounded: "{rounded.md}"
    padding: "9px 10px 9px 14px"
---

# Design System: Pacemate

## Overview

**Creative North Star: "Nattinstrumentet"**

Pacemate looks like an instrument panel read in the dark. The floor is a near-black, green-tinted night (`night-floor`). A faint 72 px grid and a soft green bloom from the top right sit behind everything, like the backlight of a cockpit display. On top of that floor, panels are calm and tonal, separated by hairline borders of green-tinted light rather than shadows. Numbers are the brightest thing on screen: large, light-weight and tabular. Signal Green appears only where a value or an action matters right now.

The interface is dense but unhurried. It is a working tool used on the phone in the morning and on the desktop for analysis, so it favours known patterns over spectacle: a top navigation pill, cards on a 12-column grid, a side drawer for session details, and charts drawn in plain SVG. Character lives in the details: the glow on today's session, the coloured stripe on each planned session, the dot that glows when a reason is good news.

Controls should feel soft and tactile. They have generous radii (10–18 px), visible hover surfaces, and filled pills for the active state. The glow must stay rare. Pacemate is never a neon gaming interface: light is used to point at something, not to decorate it.

**Key Characteristics:**
- Dark only (`color-scheme: dark`), with a green-tinted black floor and a faint grid backdrop.
- Tonal layering and hairline green borders instead of drop shadows.
- One signal colour (Signal Green). Sport and intensity colours are data, not decoration.
- Large, light-weight numerals with tabular figures everywhere.
- Soft, rounded, touchable controls with clear hover and active fills.

## Colors

The palette is a near-black green night with one bright mint signal. Muted blues, ochres and crimsons are reserved for data encoding.

### Primary
- **Signal Green** (`signal-green`): Primary buttons, the active nav item and tab, links, today's markers, the "kicker" line above headings, completed-session ticks, focus outlines, and the meter fill. Glows only on today's hero and on good-status dots.
- **Signal Green Deep** (`signal-green-deep`): The start of the meter gradient, which runs from deep to bright.
- **Signal Green Hover** (`signal-green-hover`): Primary button hover.
- **Signal Ink** (`signal-ink`): Text on Signal Green fills. Never use white on green.

### Neutral
- **Night Floor** (`night-floor`): The page background, PWA theme colour and topbar tint (at 72 % opacity with blur).
- **Instrument Panel** (`instrument-panel`): The base surface for cards, exercise rows, menus and select options. Cards are actually drawn as a vertical gradient from `rgba(21,33,28,.88)` to `rgba(13,20,17,.88)`; this hex is its flat equivalent.
- **Instrument Panel Raised** (`instrument-panel-raised`): A one-step-raised surface.
- **Drawer Well** (`drawer-well`): The background of the session drawer.
- **Tooltip Slate** (`tooltip-slate`): Tooltips, the toast and chart readouts.
- **Frost Text** (`frost-text`): Primary text and headings. Long body copy inside cards uses slightly dimmer tints (`#CBD7D1`, `#C5D3CC`, `#BFCCC6`).
- **Sage Muted** (`sage-muted`): Secondary text, labels, axis text, inactive nav items and metadata.
- **Moss Dim** (`moss-dim`): Placeholders, rest-day text and neutral bullet dots. Its contrast is too low for anything a user must read.
- **Hairlines:** `--line` `rgba(150,255,205,.09)` for default borders and dividers, and `--line2` `rgba(150,255,205,.16)` for interactive borders (inputs, ghost buttons, nav pill). Raised fills are `--raise` `rgba(255,255,255,.035)` and `--raise2` `rgba(255,255,255,.06)`.

### Data and status colors
- **Sport:** Run Blue (running), Ride Green (cycling), Strength Violet (strength), Other Amber (other). They are used for chart series, session stripes and legend swatches.
- **Intensity level (session stripes, ministrip):** Run Blue for lugnt (easy), Tempo Ochre for tempo/tröskel, Threshold Crimson for över tröskel.
- **Heart-rate zones Z1–Z5 (charts):** Run Blue, Ride Green, Tempo Ochre, Zone4 Red, Zone5 Magenta.
- **Metric colors (session charts):** Metric Pace (pace or speed), Metric HR (heart rate), Metric Cadence, Metric Power and Metric Elevation. They are soft, desaturated tints so they read as lines over the zone bands without borrowing a sport, level or zone meaning.
- **Status:** good uses Signal Green on `rgba(91,239,168,.11)`, warning uses Warn Coral on `rgba(210,79,58,.14)`, info uses Info Sky on `rgba(58,138,208,.16)`. The offline banner uses ochre at 12–45 % with `#E9D9A8` text.

### Named Rules
**The One Signal Rule.** Signal Green is the only accent colour in the interface. If something is green, it is either actionable, current (today, active) or good news.

**The Data Colours Are Not Decoration Rule.** Sport, level and zone colours only encode training data. Never use them for buttons, headings or ornament, and never reassign their meaning: blue is always easy or running.

**The Measurement Is Not The Category Rule.** A chart of a measurement (heart rate, cadence, power, pace, elevation) uses the metric colours. Sport, level and zone colours are for classifying a session or a time range, never for drawing a raw signal.

**The Rare Glow Rule.** A strong green glow (radial bloom, `box-shadow` halo) appears on today's hero card, today's week column, good-status dots and the meter fill, and nowhere else. If a new screen glows in more than one place, it is wrong.

## Typography

**Display Font:** the system UI font: SF Pro Display/Text on Apple devices, with Inter, Segoe UI and Roboto as fallbacks.
**Body Font:** the same family.

**Character:** One neutral system typeface, so the app feels native on the iPhone. Hierarchy comes from size and weight contrast: big headings and metrics run *light* (400–500) with tight negative tracking, while labels and session names run *heavy* (600). All figures are tabular (`font-variant-numeric: tabular-nums` on `body`), so columns of paces and times line up.

### Hierarchy
- **Display** (400, 3.3rem, 2.35rem on phones, line-height 1): today's session name in the hero. Only one per screen.
- **Headline** (500, 2.7rem, 2rem on phones): the page title (h1), such as "Fredag 20 november" or "Vecka 16/11 till 22/11".
- **Drawer title** (400, 2.1rem, −0.03em): the session name at the top of the drawer.
- **Title** (500, 1.45rem): section headings (h2) such as "Insikter" or "Så har veckan planerats".
- **Title small** (600, 1.06rem): card headings (h3).
- **Metric** (400, 1.9–2.1rem, −0.03em): KPI and stat numbers. Insight values use 500 at 1.3rem.
- **Body** (400, 15.5px, line-height 1.55): paragraphs are capped at 70ch and reason lists at 74ch.
- **Label** (600, 0.78–0.86rem): form labels, table headers, chip keys, tags and weekday names. They use sentence case, never uppercase.

### Named Rules
**The Light Numbers Rule.** Big numbers are thin, and small labels are bold. Never set a metric heavier than 500.

**The Sentence Case Rule.** No uppercase labels and no letter-spaced eyebrows. The kicker above a heading is Signal Green at 500 weight in sentence case.

## Layout

- **Container:** `main` is up to 1320 px wide and centred, with 40 px top, 28 px side and 100 px bottom padding. On phones the padding is 24/14/80 px.
- **Grid:** the `.cols` grid has 12 columns and a 16 px gap, with spans of 8, 6, 4 and 3. Below 1100 px, spans of 8, 6 and 4 collapse to full width and span 3 becomes 6. Below 900 px everything is full width.
- **Auto grids:** insights use `minmax(300px,1fr)`, KPIs `minmax(120px,1fr)`, stats `minmax(150px,1fr)` and form fields `minmax(220px,1fr)`.
- **Week:** 7 equal columns with 8 px gaps. Below 900 px the days stack into rows with an 86 px day label on the left.
- **Page head:** title and sub-line on the left, actions on the right, aligned to the bottom, with a 26 px gap below.
- **Rhythm:** sections are separated by h2 with 2.6rem above and 1rem below. Cards stack with 18 px between them.
- **Sticky layers:** the topbar sticks at 0. Sub-tabs and the session-page summary stick at 67 px on desktop and 104 px on phones, where the nav wraps onto its own scrolling row.
- **Breakpoints:** 1100 px, 900 px (the main phone/desktop switch) and 1320 px (offline banner margin).

## Elevation & Depth

Depth comes from tone and light, not shadow. Surfaces are semi-transparent, green-tinted gradients over the gridded floor, and each is outlined by a hairline of green-tinted light (`--line`). The topbar, sub-tabs and sticky summary use backdrop blur (10–14 px) so content slides under them like glass. Real shadows exist only on things that float above the page: the tooltip, the toast and the drawer's scrim.

### Shadow Vocabulary
- **Float** (`box-shadow: 0 8px 24px rgba(0,0,0,.45)`): the chart tooltip.
- **Toast** (`box-shadow: 0 10px 30px rgba(0,0,0,.5)`): the toast notification.
- **Today halo** (`box-shadow: 0 0 0 1px rgba(91,239,168,.2), 0 0 28px rgba(64,220,140,.12)`): today's column in the week view.
- **Status glow** (`box-shadow: 0 0 0 4px rgba(91,239,168,.15), 0 0 14px rgba(91,239,168,.6)`): the readiness status dot.
- **Inset active** (`box-shadow: inset 0 0 0 1px rgba(91,239,168,.22)`): the active nav item.

### Named Rules
**The Flat Panel Rule.** Cards never cast drop shadows. A card is separated from the floor by its gradient fill and a 1 px `--line` border only.

## Shapes

Shapes are soft, rounded rectangles throughout, with radius growing with the size of the surface: tags and code use 5–7 px, chips and nav items 9 px, buttons, inputs and session blocks 10 px, small panels 14 px, cards 18 px and the hero 22 px. Pills (99 px) are used only for meter tracks. The app icon is a 14 px-radius squircle with a pulse line, and that pulse is the brand's only figurative mark. Data marks use small radii: 3 px for legend swatches and 3–4 px for chart bars. Session blocks carry a 3 px rounded vertical stripe on their left edge in the intensity colour.

## Components

### Buttons
Soft, filled and clearly pressable.
- **Shape:** gently rounded (10 px), with weight 600 at 0.93rem.
- **Primary:** a Signal Green fill with Signal Ink text. Hover lightens it to Signal Green Hover over a 150 ms transition.
- **Ghost:** transparent with a `--line2` border and Frost Text. Hover adds a `--raise` fill and a green-tinted border at `rgba(91,239,168,.45)`.
- **Quiet:** borderless Sage Muted text. Hover shows a `--raise` fill and Frost Text.
- **Focus:** a 2 px Signal Green outline with a 2 px offset on every interactive element.
- **Disabled:** 45 % opacity.

### Chips and tags
- **Chip:** a `--raise` fill, `--line` border and 9 px radius. The key is in Sage Muted and the value in bold Frost Text. The "place" variant tints border and fill green and turns the value Signal Green.
- **Tag and pill:** small 600-weight labels on tinted status fills (good, warn, info), with a 7 px radius.

### Cards / Containers
- **Corner Style:** 18 px (`--r`). Insight cards use 16 px, day columns and list rows 14 px.
- **Background:** a vertical gradient from `rgba(21,33,28,.88)` to `rgba(13,20,17,.88)` with a 4 px backdrop blur.
- **Border:** 1 px `--line`.
- **Internal Padding:** 22×24 px on desktop and 18×16 px on phones.
- **Hover (clickable rows):** the border shifts to `rgba(91,239,168,.35)` and the gradient brightens slightly.

### Inputs / Fields
- **Style:** a 3 % white fill, `--line2` border, 10 px radius and 9×11 px padding. Placeholders are in Moss Dim.
- **Labels:** above the field, 600 weight at 0.84rem in Sage Muted.
- **Focus:** a 2 px Signal Green outline.
- **Checkboxes:** native, with `accent-color` set to Signal Green.

### Navigation
- **Topbar:** sticky, Night Floor at 72 % opacity with a 14 px blur and saturation. It is a three-column grid: brand on the left, nav pill in the centre, settings and sync on the right.
- **Nav pill:** a container with a `--line2` border and 12 px radius. Items are Sage Muted, become Frost Text on a `--raise` fill on hover, and turn Signal Green on a 10 % green fill with an inset hairline when active.
- **Phone:** the nav pill drops to a full-width, horizontally scrolling row under the brand.
- **Sub-tabs and segmented control:** the same language as the nav pill, at a smaller size.

### Today hero (signature)
The only place the night lights up. It has a 22 px radius, a radial green bloom in the top-right corner over a dark green diagonal gradient, its own masked 36 px grid fading out from that corner, and a green-tinted border. It contains a Signal Green kicker, a Display session name, chips, the intensity profile bar, a short reason and a primary action.

### Session block (signature)
A full-width button inside a day column with a `--raise` fill, 10 px radius and a 3 px intensity stripe inset on the left. It shows the name in 600 weight and the meta line in small Sage Muted. Each state has its own look:
- **Done:** green tint and a ✓ prefix.
- **Missed, skipped or moved:** transparent with a dashed border and struck-through name.
- **Indoor or location:** a small green outlined badge.

### Reason list ("varför")
A bullet list where each reason gets a 6 px dot. Good reasons have a Signal Green dot with a soft glow and warnings a coral dot. Text is set in dimmed Frost at 0.92rem, capped at 74ch. This is how the "always a why" principle is drawn.

### Drawer
The right-hand session panel is up to 620 px wide on a Drawer Well background with a `--line2` left border. It slides in over 220 ms and the scrim fades in over 180 ms. Its header carries a smaller green bloom.

## Do's and Don'ts

### Do:
- **Do** build on the tokens in `web/style.css` (`--bg`, `--panel`, `--line`, `--accent` …) instead of new hex values.
- **Do** keep Signal Green for the actionable, the current and good news (the One Signal Rule).
- **Do** set metrics large and light (400, about 2rem, −0.03em) with tabular figures, and labels small and bold (600, about 0.84rem, sentence case).
- **Do** separate surfaces with the gradient panel fill and a 1 px `--line` hairline.
- **Do** give every interactive element a visible hover fill and the 2 px Signal Green focus outline.
- **Do** keep controls soft and touchable: 10 px radius for controls, 14–18 px for containers, and at least 38 px tap height for icon buttons.
- **Do** honour `prefers-reduced-motion` by turning off drawer, scrim, toast and button transitions.

### Don't:
- **Don't** let it turn into a neon gaming interface: no glowing borders on ordinary cards, no multicolour glows, and no stacked blooms. The strong glow belongs to today's hero alone (the Rare Glow Rule).
- **Don't** use sport, intensity or zone colours for UI chrome, and don't change what they mean.
- **Don't** add drop shadows to cards or panels.
- **Don't** add a light theme or white surfaces. Pacemate is dark only.
- **Don't** use uppercase or letter-spaced labels.
- **Don't** use Moss Dim (`#5F7068`) for text the user has to read.
- **Don't** introduce a second typeface. The system UI font is the brand's type.
