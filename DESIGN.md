---
version: alpha
name: Music Downloader Dark Audio Studio
description: High-contrast obsidian desktop UI tokens mirrored from the authoritative Figma file (QqitVF3gDUDHr2PapvKgPT).
colors:
  primary: "#22D3EE"
  primaryHover: "#38BDF8"
  primaryPressed: "#0891B2"
  bgCanvas: "#0F1115"
  bgSurface: "#161920"
  bgSurfaceAlt: "#1C2029"
  bgSurfaceHover: "#232834"
  bgInput: "#12151B"
  bgSelected: "#19323C"
  borderSubtle: "#262B36"
  borderStrong: "#5D687E"
  borderFocus: "#22D3EE"
  textPrimary: "#F3F5F8"
  textSecondary: "#A6B0C0"
  textMuted: "#8C96A8"
  textOnAccent: "#081014"
  statusSuccessBg: "#132A22"
  statusSuccessFg: "#4ADE80"
  statusWarningBg: "#2D2414"
  statusWarningFg: "#FBBF24"
  statusDangerBg: "#2E161B"
  statusDangerFg: "#F87171"
  statusInfoBg: "#152536"
  statusInfoFg: "#60A5FA"
typography:
  windowTitle:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: 600
    lineHeight: 1.375
    letterSpacing: "-0.01em"
  sectionHeading:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: 600
    lineHeight: 1.38
  body:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.38
  control:
    fontFamily: Inter
    fontSize: 12.5px
    fontWeight: 500
    lineHeight: 1.28
  columnHeader:
    fontFamily: Inter
    fontSize: 11px
    fontWeight: 600
    lineHeight: 1.27
    letterSpacing: "0.04em"
  monoMeta:
    fontFamily: JetBrains Mono
    fontSize: 11.5px
    fontWeight: 400
    lineHeight: 1.4
  monoBadge:
    fontFamily: JetBrains Mono
    fontSize: 11px
    fontWeight: 500
    lineHeight: 1.27
rounded:
  control: 6px
  panel: 8px
  pill: 999px
spacing:
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 20px
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.textOnAccent}"
    rounded: "{rounded.control}"
    padding: 8px
  button-primary-hover:
    backgroundColor: "{colors.primaryHover}"
    textColor: "{colors.textOnAccent}"
    rounded: "{rounded.control}"
    padding: 8px
  button-primary-pressed:
    backgroundColor: "{colors.primaryPressed}"
    textColor: "{colors.textOnAccent}"
    rounded: "{rounded.control}"
    padding: 8px
  button-secondary:
    backgroundColor: "{colors.bgSurfaceHover}"
    textColor: "{colors.textPrimary}"
    rounded: "{rounded.control}"
    padding: 8px
  button-destructive:
    backgroundColor: "{colors.statusDangerBg}"
    textColor: "{colors.statusDangerFg}"
    rounded: "{rounded.control}"
    padding: 8px
  button-ghost:
    backgroundColor: "{colors.bgSurface}"
    textColor: "{colors.textSecondary}"
    rounded: "{rounded.control}"
    padding: 6px
  input-field:
    backgroundColor: "{colors.bgInput}"
    textColor: "{colors.textPrimary}"
    rounded: "{rounded.control}"
    padding: 8px
  surface-panel:
    backgroundColor: "{colors.bgSurface}"
    textColor: "{colors.textPrimary}"
    rounded: "{rounded.panel}"
    padding: 16px
  table-row-alt:
    backgroundColor: "{colors.bgSurfaceAlt}"
    textColor: "{colors.textPrimary}"
    padding: 6px
  table-row-selected:
    backgroundColor: "{colors.bgSelected}"
    textColor: "{colors.textPrimary}"
    padding: 6px
  badge-downloaded:
    backgroundColor: "{colors.statusSuccessBg}"
    textColor: "{colors.statusSuccessFg}"
    rounded: "{rounded.pill}"
    padding: 4px
  badge-running:
    backgroundColor: "{colors.statusInfoBg}"
    textColor: "{colors.statusInfoFg}"
    rounded: "{rounded.pill}"
    padding: 4px
  badge-pending:
    backgroundColor: "{colors.statusWarningBg}"
    textColor: "{colors.statusWarningFg}"
    rounded: "{rounded.pill}"
    padding: 4px
  badge-skipped:
    backgroundColor: "{colors.bgSurfaceAlt}"
    textColor: "{colors.textMuted}"
    rounded: "{rounded.pill}"
    padding: 4px
  badge-failed:
    backgroundColor: "{colors.statusDangerBg}"
    textColor: "{colors.statusDangerFg}"
    rounded: "{rounded.pill}"
    padding: 4px
  canvas-frame:
    backgroundColor: "{colors.bgCanvas}"
    textColor: "{colors.textPrimary}"
  border-hairline:
    backgroundColor: "{colors.borderSubtle}"
  border-control:
    backgroundColor: "{colors.borderStrong}"
  border-focus-ring:
    backgroundColor: "{colors.borderFocus}"
---

## Overview

**Visual Source of Truth:** [Music Downloader — Desktop GUI (Figma)](https://www.figma.com/design/QqitVF3gDUDHr2PapvKgPT/Music-Downloader-%E2%80%94-Desktop-GUI)

- `Cover` (`0:1`, frame `1:45`)
- `Foundations / Tokens` (`1:2`, frame `3:2`, variable collection `MDL Tokens`)
- `Components` (`1:3`, frame `3:108`)
- `Current / Ready for Dev` (`1:4`): `01 — Download Tab` (`2:2`), `02 — Queue Tab` (`3:161`), `03 — Config Tab` (`3:250`)

This file is the machine-readable token mirror synced with the Figma file. Update Figma first for visual changes and keep `DESIGN.md` and `src/gui.py` aligned 1:1.

## Colors

Deep neutral obsidian surfaces (`#0F1115`, `#161920`, `#1C2029`) keep focus on track metadata and status states. A single studio cyan accent (`#22D3EE`) reserves visual weight for the primary action in each view (`Search`, `Start queue`, `Save config`). Every foreground/background text pair meets WCAG AA (`>= 4.5:1`), and interactive control borders (`#5D687E`) exceed `3.0:1` against `#12151B`.

## Typography

`Inter` (falling back to platform sans-serif in PyQt6) handles headings, labels, and track titles; `JetBrains Mono` (falling back to platform monospace) handles durations, version badges, paths, and activity logs so tabular numbers stay aligned.

## Layout

- Canonical desktop frame: `1040×740` (minimum `860×620`), `20px` horizontal / `16px` vertical margins.
- Slim `52px` top header bar with brand mark, title, version pill, and right-aligned engine config chip.
- Clean underline tab strip with 3 tabs (`Download`, `Queue`, `Config`).
- Stretch primary columns (`Artist / Album / Track` and `Track / Source`) with fixed metadata columns (`Duration`, `Explicit`, `Status`, `Progress`).
- Horizontal action toolbars above tables rather than stacked full-width buttons.
- Config tab puts core sections (`deezer`, `soundcloud`, `downloads`, `spotify`, `conversion`, `database`) first in clean cards and tucks inactive upstream streamrip sections inside a collapsible section at the bottom.

## Shapes

`8px` corners on elevated panels, tables, and config cards; `6px` corners on buttons and inputs; `999px` pill radius for status and version badges.

## Components

- **Buttons:** Primary (`button-primary`) for one dominant CTA per tab; Secondary (`button-secondary`) for supporting actions; Destructive (`button-destructive`) for `Cancel`; Ghost (`button-ghost`) for low-emphasis utilities (`Change…`, `Export JSON…`).
- **Tables & Trees:** Explicit dark alternating row color (`#1C2029`) and selected row tint (`#19323C`) with `#F3F5F8` text — never fall back to Qt's default white zebra stripe.
- **Checkboxes:** Explicit dark unchecked box with `1px` `#5D687E` border and `#22D3EE` checked fill so checkboxes remain clearly visible on dark surfaces.
- **Progress Bars:** Slim `8px` rounded track (`#12151B`) with `#22D3EE` fill.

## Do's and Don'ts

- **Do** keep `src/gui.py` palette constants sourced from the exact hex values in this spec and Figma `MDL Tokens`.
- **Do** preserve all `MainWindow` public widgets/methods and the exact `["Download", "Queue", "Config"]` tab titles tested by `tests/test_gui.py` and `scripts/smoke-installed.py`.
- **Don't** stack full-width primary-colored buttons vertically or use unstyled `setAlternatingRowColors(True)` without setting `alternate-background-color` in QSS.
