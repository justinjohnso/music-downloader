---
version: alpha
name: Music Downloader Studio Graphite
description: Warm neutral graphite desktop UI tokens mirrored from the authoritative Figma file (QqitVF3gDUDHr2PapvKgPT).
colors:
  primary: "#E59A38"
  primaryHover: "#F0AB4F"
  primaryPressed: "#C98124"
  bgCanvas: "#141416"
  bgSurface: "#1B1B1E"
  bgSurfaceAlt: "#202024"
  bgSurfaceHover: "#28282E"
  bgInput: "#101012"
  bgSelected: "#2E2416"
  borderSubtle: "#2C2C32"
  borderStrong: "#62626C"
  borderFocus: "#E59A38"
  textPrimary: "#ECECEF"
  textSecondary: "#B0B0B8"
  textMuted: "#91919C"
  textOnAccent: "#14110C"
  statusSuccessBg: "#182920"
  statusSuccessFg: "#5CC98A"
  statusWarningBg: "#2D2313"
  statusWarningFg: "#EAA949"
  statusDangerBg: "#2E191B"
  statusDangerFg: "#E87A7A"
  statusInfoBg: "#192433"
  statusInfoFg: "#7EB4F7"
typography:
  windowTitle:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: 600
    lineHeight: 1.375
  sectionHeading:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: 600
    lineHeight: 1.43
  body:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.38
  control:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: 500
    lineHeight: 1.38
  caption:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: 400
    lineHeight: 1.33
  columnHeader:
    fontFamily: Inter
    fontSize: 11px
    fontWeight: 600
    lineHeight: 1.27
    letterSpacing: "0.04em"
  monoMeta:
    fontFamily: JetBrains Mono
    fontSize: 12px
    fontWeight: 400
    lineHeight: 1.33
rounded:
  badge: 4px
  control: 6px
  panel: 8px
  modal: 10px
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
    rounded: "{rounded.badge}"
    padding: 4px
  badge-running:
    backgroundColor: "{colors.statusInfoBg}"
    textColor: "{colors.statusInfoFg}"
    rounded: "{rounded.badge}"
    padding: 4px
  badge-pending:
    backgroundColor: "{colors.statusWarningBg}"
    textColor: "{colors.statusWarningFg}"
    rounded: "{rounded.badge}"
    padding: 4px
  badge-skipped:
    backgroundColor: "{colors.bgSurfaceAlt}"
    textColor: "{colors.textSecondary}"
    rounded: "{rounded.badge}"
    padding: 4px
  badge-failed:
    backgroundColor: "{colors.statusDangerBg}"
    textColor: "{colors.statusDangerFg}"
    rounded: "{rounded.badge}"
    padding: 4px
  canvas-frame:
    backgroundColor: "{colors.bgCanvas}"
    textColor: "{colors.textPrimary}"
  status-bar:
    backgroundColor: "{colors.bgSurface}"
    textColor: "{colors.textMuted}"
    padding: 6px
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
- `Foundations / Tokens` (`1:2`, frame `3:2`, variable collection `MDL Tokens`, mode `Studio Graphite`)
- `Components` (`1:3`, frame `3:108`, 8 interactive Component Sets)
- `Current / Ready for Dev` (`1:4`):
  - `01a — Download (Empty)` (`15:2`)
  - `01b — Download (Results)` (`15:47`)
  - `02a — Queue (Empty)` (`15:130`)
  - `02b — Queue (Active)` (`15:167`)
  - `03 — Config (Preferences)` (`15:244`)
  - `04 — Setup Dialog` (`15:330`)
  - `05 — Rematch Dialog` (`15:356`)
- `Archive` (`9:46`): superseded v1.0 frames preserved with changelog (`9:47`)

This file is the machine-readable token mirror synced with the Figma file. Update Figma first for visual changes and keep `DESIGN.md` and `src/gui.py` aligned 1:1.

## Colors

Warm neutral graphite surfaces (`#141416`, `#1B1B1E`, `#202024`) keep visual focus on track metadata and transfer states. A single restrained analog-amber hardware accent (`#E59A38`) marks the dominant action per context (`Search`, `Download` when tracks are selected, `Start queue` when items are pending, `Save config`). Every foreground/background text pair meets WCAG AA/AAA (`>= 5.5:1`), and control borders (`#62626C`) exceed `3.1:1` against `#141416` and `#101012`.

## Typography

Native platform sans (`SF Pro Text` / `Segoe UI` / `Inter`) handles UI copy at integer `px` sizes (`11px`, `12px`, `13px`, `14px`, `16px`); tabular monospace (`SF Mono` / `JetBrains Mono`, `12px`) is explicitly applied to track durations, numeric steppers, queue summaries, config paths, and activity logs.

## Layout

- Canonical desktop frame: `1040×740` (minimum `860×620`), `20px` horizontal / `16px` vertical margins.
- Unified `40px` top tab bar (`Download`, `Queue`, `Config`) with quiet right-aligned `Engine: Default ▾` picker—no redundant branded web header bar.
- Contextual action states: `Download` / `Queue selected` / `Cancel` on Download and `Start queue` / `Stop` / `Retry` / `Rematch` / `Remove` / `Clear finished` / `Export JSON…` on Queue enable strictly when applicable; `Cancel` never stays red while idle.
- Dedicated empty states on Download and Queue; `Activity log` starts collapsed into a `30px` bottom status bar (`Ready · 0 queued | Activity log ▴`) and expands on toggle.
- Native desktop Preferences layout on Config: `208px` left category rail (`Deezer`, `SoundCloud`, `Downloads`, `Conversion`, `Database`, plus collapsible `Other engines`) paired with a clean single-column hairline form featuring humanized labels, inline `Show`/`Browse…` controls, bounded quality dropdown, and in-place reload after Setup.
- Native right-aligned modal button bars (`[ Cancel ] [ Primary CTA ]`) on Setup (`540×340`) and Rematch (`620×440`).

## Shapes

`4px` corners on compact status pills; `6px` corners on buttons, inputs, and sidebar items; `8px` corners on tables and empty-state frames; `10px` corners on modal dialogs.

## Components

- **Buttons:** Primary (`#E59A38` with `#14110C` ink) for one dominant action; Secondary (`#28282E` with `#62626C` border); Destructive (`#2E191B` / `#E87A7A`, enabled only while stopping active work); Ghost for low-emphasis actions.
- **Status Badges:** Color-vision-safe tinted pills pairing a monochrome glyph (`✓ Downloaded`, `● Running`, `○ Pending`, `– Skipped`, `✕ Failed`, `✕ Cancelled`) with muted semantic fills and distinct progress bar states (amber running, green done, neutral grey skipped, empty idle/failed).
- **Custom Controls (`StudioStyle`):** Cross-platform `QProxyStyle` paints both dark checkboxes (`PE_IndicatorCheckBox`) and high-contrast `#B0B0B8` spinbox/combobox chevrons (`PE_IndicatorSpinUp`, `PE_IndicatorSpinDown`, `PE_IndicatorArrowDown`) so controls never vanish on dark backgrounds.

## Do's and Don'ts

- **Do** keep `src/gui.py` palette constants sourced from the exact hex values in this spec and Figma `MDL Tokens`.
- **Do** preserve all `MainWindow` public widgets/methods and the exact `["Download", "Queue", "Config"]` tab titles tested by `tests/test_gui.py` and `scripts/smoke-installed.py`.
- **Don't** leave idle destructive buttons highlighted red, dump raw snake_case TOML keys into card grids, or omit `Cancel` buttons from modal dialogs.
