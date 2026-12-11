---
name: "Nordic Plum"
description: "Soft dark-charcoal design system with electric orchid-plum primary, sky-blue and sage-mint semantic accents, and generous 12px–16px radii."
---

**Version:** `1.0`  
**AGY CLI Session ID:** `6ee48675-c2d8-4284-ae21-6239cbb385f4`

## Changelog
- `1.0` — Saved the Nordic Plum design system specification as `DESIGN.md` for the Phase 5 TAG Web UI.

---

## Overview

Nordic Plum pairs a soft charcoal ground (`#14151A`) with calm electric orchid (`#D8B4FE`), sky blue (`#7DD3FC`), sage mint (`#6EE7B7`), and coral rose (`#FDA4AF`), using generous 12px–16px rounded containers for an approachable, low-fatigue dark mode.

## Colors

```yaml
colors:
  success: "#6EE7B7"
  on-success: "#064E3B"
  success-container: "#065F46"
  on-success-container: "#D1FAE5"
  warning: "#7DD3FC"
  on-warning: "#0C4A6E"
  warning-container: "#075985"
  on-warning-container: "#E0F2FE"
  dark:
    primary: "#D8B4FE"
    on-primary: "#3B0764"
    primary-container: "#A855F7"
    on-primary-container: "#181718"
    secondary: "#FDA4AF"
    on-secondary: "#881337"
    secondary-container: "#9F1239"
    on-secondary-container: "#FFE4E6"
    background: "#14151A"
    on-background: "#ECECF1"
    surface: "#14151A"
    surface-container-lowest: "#0E0F13"
    surface-container-low: "#1B1D24"
    surface-container: "#22252E"
    surface-container-high: "#2C303B"
    on-surface: "#ECECF1"
    on-surface-variant: "#A8ABB8"
    outline: "#7D8292"
    outline-variant: "#323642"
```

## Typography

**Bricolage Grotesque** for expressive headings, **Plus Jakarta Sans** for smooth UI copy, and **JetBrains Mono** for monospaced values, IDs, and tabular data.

```yaml
typography:
  headline-lg:
    fontFamily: "Bricolage Grotesque"
    fontSize: 25px
    fontWeight: 700
    lineHeight: 31px
    letterSpacing: -0.3px
  headline-md:
    fontFamily: "Bricolage Grotesque"
    fontSize: 19px
    fontWeight: 700
    lineHeight: 25px
    letterSpacing: -0.1px
  title-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 15px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: 0px
  body-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 21px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 13px
    fontWeight: 600
    lineHeight: 18px
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.2px
  mono-sm:
    fontFamily: "JetBrains Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
  mono-xs:
    fontFamily: "JetBrains Mono"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 40px
```

## Elevation & Depth

Soft tonal dark layers (`#14151A` → `#1B1D24` → `#22252E`) with subtle `#323642` borders.

## Shapes

Soft, approachable 12px–16px radii for cards and panels, 8px for buttons.

```yaml
rounded:
  sm: 8px
  DEFAULT: 10px
  md: 12px
  lg: 16px
  full: 9999px
```

## Motion & Micro-interaction

```yaml
motion:
  state-change:
    duration: 180ms
    delay: 0ms
    timingFunction: ease-out
```

## Voice & Content Strategy

Calm, clear, approachable voice in sentence case with tabular numerals for aligned metrics.
