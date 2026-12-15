---
name: VieGo
description: A post office of verified facts about Vietnam's new administrative map and its tourist places.
colors:
  stamp-paper: "#f4efe2"
  paper-face: "#fbf8ef"
  paper-deep: "#ebe3cf"
  letter-paper: "#fffdf7"
  rule-buff: "#d8ccb1"
  ink: "#1c1a17"
  ink-soft: "#4a463e"
  muted-umber: "#6b6455"
  postal-blue: "#1f4e79"
  postal-deep: "#163a5c"
  postal-soft: "#dfe7ef"
  cinnabar: "#b8322a"
  ochre-text: "#7a5a0c"
  ink-sage: "#bccfb2"
  ink-ochre: "#e6d098"
  ink-slate: "#bccbdc"
  ink-brick: "#e0b8a8"
typography:
  denomination:
    fontFamily: "Be Vietnam Pro, Segoe UI, system-ui, sans-serif"
    fontSize: "26px"
    fontWeight: 800
    letterSpacing: "0.06em"
    fontFeature: "tnum"
  wordmark:
    fontFamily: "Be Vietnam Pro, Segoe UI, system-ui, sans-serif"
    fontSize: "23px"
    fontWeight: 800
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Be Vietnam Pro, Segoe UI, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.55
    fontFeature: "tnum"
  answer:
    fontFamily: "Be Vietnam Pro, Segoe UI, system-ui, sans-serif"
    fontSize: "15.5px"
    fontWeight: 400
    lineHeight: 1.55
    fontFeature: "tnum"
  control:
    fontFamily: "Be Vietnam Pro, Segoe UI, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 600
    fontFeature: "tnum"
  meta:
    fontFamily: "Be Vietnam Pro, Segoe UI, system-ui, sans-serif"
    fontSize: "12.5px"
    fontWeight: 600
    fontFeature: "tnum"
  label:
    fontFamily: "Be Vietnam Pro, Segoe UI, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 600
    letterSpacing: "0.03em"
rounded:
  mark: "2px"
  bubble-shoulder: "3px"
  control: "8px"
  composer: "10px"
  bubble: "14px"
  pill: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "14px"
  lg: "20px"
  gutter: "28px"
components:
  button-send:
    backgroundColor: "{colors.postal-blue}"
    textColor: "{colors.paper-face}"
    typography: "{typography.control}"
    rounded: "{rounded.composer}"
    height: "48px"
    padding: "0 20px"
  button-send-hover:
    backgroundColor: "{colors.postal-deep}"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.postal-blue}"
    typography: "{typography.control}"
    rounded: "{rounded.control}"
    padding: "8px 16px"
  button-ghost-hover:
    backgroundColor: "{colors.postal-soft}"
  chip-suggestion:
    backgroundColor: "transparent"
    textColor: "{colors.postal-blue}"
    rounded: "{rounded.pill}"
    padding: "7px 14px"
  chip-suggestion-hover:
    backgroundColor: "{colors.postal-soft}"
  input-composer:
    backgroundColor: "{colors.letter-paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.composer}"
    padding: "12px 14px"
  bubble-user:
    backgroundColor: "{colors.postal-blue}"
    textColor: "{colors.paper-face}"
    padding: "10px 16px"
  bubble-answer:
    backgroundColor: "{colors.letter-paper}"
    textColor: "{colors.ink}"
    typography: "{typography.answer}"
    padding: "14px 18px"
  top-bar:
    backgroundColor: "{colors.postal-blue}"
    textColor: "{colors.paper-face}"
    height: "64px"
    padding: "0 28px"
---

# Design System: VieGo

## Overview

**Creative North Star: "The Post Office of Verified Facts"**

VieGo is a postage stamp and a postmark. The ground is stamp-paper cream, the shell is postal blue, and Vietnam sits on a perforated stamp face in flat, muted stamp inks. An answer that has been checked is delivered like mail: a round cinnabar postmark is struck across the corner of its card, carrying the province and the date the fact is valid for, while the same province is ringed on the stamp map. Partial or refused answers carry no postmark and say why in ochre.

The system is calm and dense enough for a working tool: one typeface, a small set of paper tones, one shell colour, and one rare red. Rarity is how the red earns meaning. It rejects the generic AI-chat look (white page, blue bubbles on white) and the dark neon assistant.

**Key Characteristics:**
- Cream paper ground, postal-blue shell, cinnabar held back for verified state.
- The map is a perforated stamp; perforation lives on the map panel only.
- Flat stamp inks (sage, ochre, slate, brick) for provinces; postal blue for anything interactive on the map.
- One family, Be Vietnam Pro, in 400 / 600 / 800, with tabular figures everywhere.
- Vietnam shown whole: Hoàng Sa and Trường Sa are always drawn and labelled.

## Colors

Stamp paper and postal blue carry the whole shell; one red is kept for the moment a fact is verified.

### Primary
- **Postal Blue** (#1f4e79): the top bar, user bubbles, the send button, outlines of ghost buttons and chips, the composer border, focus outlines, links, place names in answers, and map hover / mentioned / focused provinces and islets.
- **Postal Deep** (#163a5c): hover for filled postal-blue controls.
- **Postal Wash** (#dfe7ef): hover fill for outlined controls and the composer's focus halo.

### Secondary
- **Cinnabar** (#b8322a): verified state only. See The Cinnabar Rule.

### Tertiary
- **Ochre Text** (#7a5a0c): caution voice. Partial, abstained and needs-clarification status labels, the "not sent" error prefix, and the strike-through on former place names.
- **Stamp Inks** (sage #bccfb2, ochre #e6d098, slate #bccbdc, brick #e0b8a8): the four province fills on the map, assigned so neighbours differ. Stamp ochre doubles as the underline under place names and the highlight behind a current (post-merger) place name.

### Neutral
- **Stamp Paper** (#f4efe2): page ground.
- **Paper Face** (#fbf8ef): the stamp face, text on postal blue, and province stroke.
- **Paper Deep** (#ebe3cf): deeper paper tone held in the palette.
- **Letter Paper** (#fffdf7): answer cards, the composer and the province select. Used in three places as a literal; it is not yet a `:root` variable.
- **Buff Rule** (#d8ccb1): hairline borders, the dashed meta divider, source-card rule, disabled outlines, scrollbars.
- **Ink** (#1c1a17), **Ink Soft** (#4a463e), **Muted Umber** (#6b6455): body text, secondary text and the greeting, then labels, meta, credit and placeholders.

### Named Rules
**The Cinnabar Rule.** Cinnabar (#b8322a) appears in exactly three places: the struck postmark, the map focus ring, and the answer status label when that answer's postmark is struck. A checked answer without a dated fact stays postal blue. Never use cinnabar for send, primary actions, errors, hover, or decoration.

**The Postal Action Rule.** Send and every primary or interactive action is postal blue (#1f4e79), filled or outlined. Hover darkens to Postal Deep (filled) or washes with Postal Wash (outlined).

## Typography

**Display Font:** Be Vietnam Pro (with Segoe UI, system-ui, sans-serif)
**Body Font:** Be Vietnam Pro
**Label/Mono Font:** Be Vietnam Pro

**Character:** A single family drawn for Vietnamese diacritics, self-hosted in 400, 600 and 800 with Vietnamese, Latin-ext and Latin subsets. Weight, not a second face, makes the hierarchy: 800 for the wordmark, the stamp denomination and the postmark lettering, 600 for controls and labels, 400 for reading.

### Hierarchy
- **Denomination** (800, 26px, 0.06em, uppercase): the stamp's country line, "VIỆT NAM". 18px on narrow screens.
- **Wordmark** (800, 23px, -0.01em): "VieGo" in the bar. 20px on narrow screens.
- **Answer** (400, 15.5px, 1.55): assistant answer text. Greeting is 16px in Ink Soft.
- **Body** (400, 15px, 1.55): base text, user bubbles, the denomination value (600).
- **Control** (600, 14px): bar button, chips (400), map hint, ghost buttons.
- **Meta** (12.5px): status label (600), timing, copy link. Sources summary is 13px / 600.
- **Label** (600, 12px, 0.03em): form labels and the map credit (400).
- **Map labels**: archipelago names 600 / 15px / 0.04em in postal blue; the sea name 400 / 13px / 0.32em in muted blue (#4d6b87), cartographic letter-spacing.

### Named Rules
**The One Family Rule.** Be Vietnam Pro is the only typeface, including inside the SVG postmark and map labels. No second display face, no system display fallback chosen on purpose.

**The Tabular Rule.** `font-variant-numeric: tabular-nums` is set on the body and inherited everywhere: codes, dates, timings and counts line up.

## Layout

A desk: a fixed 64px postal-blue bar, then a two-column grid with the stamp map on the left (`minmax(360px, 42%)`) and the conversation on the right (capped at 820px wide, messages at `min(88%, 680px)`). Gutters are 28px with 24px top padding; message rhythm is 14px; chip and control gaps are 8px. The composer is pinned under the messages.

At 820px and below the bar drops to 56px and the tagline hides, the desk becomes a single column with 14px gutters, and the stamp folds into a short strip above the chat: the denomination, a 62x64px postal-blue miniature of the whole map with both archipelagos still visible, and a "Xem bản đồ" pill. Opening the strip gives the map the full height and hides the chat. The send label collapses to its arrow.

## Elevation & Depth

Mostly flat paper. Depth is a stack of paper tones, with two soft ambient shadows: one under the stamp sheet so it lifts off the page like a stamp on a desk, one barely-there under answer cards. No hard offset shadows, no glows.

### Shadow Vocabulary
- **Stamp lift** (`filter: drop-shadow(0 6px 14px rgba(28, 26, 23, 0.13))`): the stamp sheet only, applied as a filter so it follows the perforated edge.
- **Letter rest** (`box-shadow: 0 2px 6px rgba(28, 26, 23, 0.05)`): assistant answer cards.

## Shapes

Square-shouldered. Controls are gently rounded (8px), the composer and send button slightly more (10px), chips and the mobile map toggle are full pills. Chat bubbles are 14px with one 3px "shoulder" at the speaker's corner (bottom-right for the user, top-left for the assistant). Borders are 1.5px on controls, 2px on the composer and the stamp's postal-blue frame, 1px hairlines elsewhere.

**The Perforation Rule.** The perforated edge (5.5px holes on a 15px step, cut by a radial-gradient mask) belongs to the map stamp face only. Cards, bubbles and buttons never perforate.

## Components

### Buttons
- **Shape:** gently rounded (8px); send is 10px and 48px tall.
- **Send:** postal-blue fill, paper-face text, 600, arrow icon in inline SVG; hover Postal Deep; disabled is a greyed blue (#a9b8c6).
- **Ghost:** 1.5px postal-blue outline, postal-blue text, transparent; hover Postal Wash; disabled takes the buff rule and muted text.
- **Bar button:** outlined in a light blue (#8fb0cf) on the bar, paper-face text, hover Postal Deep, focus outline in paper-face.
- **Link button:** borderless postal-blue 600 text, underline on hover ("Sao chép").

### Chips
- **Style:** 1.5px postal-blue outline, postal-blue 14px text, pill radius, 7px 14px padding.
- **State:** hover fills Postal Wash. Suggestions only; no selected state.

### Cards / Containers
- **Answer card:** Letter Paper, 1px buff rule, 14px radius with a 3px top-left shoulder, 14px 18px padding, Letter rest shadow. A dashed buff divider separates the answer from its meta row; sources open in a details block with a 1px left rule per source.
- **User bubble:** postal-blue fill, paper-face text, 14px radius with a 3px bottom-right shoulder.

### Inputs / Fields
- **Composer:** Letter Paper, 2px postal-blue border, 10px radius, postal-blue caret; focus adds a 3px Postal Wash outline.
- **Select:** Letter Paper, 1.5px buff rule, 8px radius.
- **Focus (global):** 2.5px postal-blue outline, 2px offset.

### Navigation
- **Top bar:** postal blue, 64px, wordmark with a postmark-ring brand mark (two rings, the outer solid and the inner dashed, around a bold V, in paper-face on the bar; the favicon is the same mark in postal blue on a paper-face disc), tagline in light blue (#c9d7e5), a status with a small coloured dot, and the "Trò chuyện mới" bar button.

### Stamp Map (signature)
The country on a perforated stamp face framed by a 2px postal-blue rule, with the denomination line on top. Provinces fill with the four stamp inks and a 0.9 paper-face stroke; hover and focus fill postal blue, provinces mentioned in the latest answer fill postal blue at 0.78. One focus ring at a time, a 2.4 cinnabar stroke around the focused province. Hoàng Sa and Trường Sa islets are postal-blue dots with their archipelago labels and the sea name. Geometry comes from vn-map.json and the source is credited under the stamp.

### Postmark (signature)
A 96px round cinnabar SVG mark (74px on narrow screens), rotated -11deg and struck across the top-right corner of a verified answer card, which gains extra right padding to receive it. "ĐÃ KIỂM TRA" runs along the top, the province name along the bottom, the data date across the middle, all in Be Vietnam Pro 800. A fresh postmark presses in over 0.55s (`cubic-bezier(0.16, 1, 0.3, 1)`, dropping from 1.35 scale); reduced motion shows it already struck.

### Place names
In answers, place names are postal blue 600 with a 3px stamp-ochre underline. A former name is struck through in ochre and drops to 400 Ink Soft; the current name sits on a stamp-ochre highlight.

## Do's and Don'ts

### Do:
- **Do** keep cinnabar (#b8322a) to the struck postmark, the map focus ring and the verified status label of a postmarked answer.
- **Do** make send and every primary action postal blue (#1f4e79), hovering to #163a5c.
- **Do** always draw and label Hoàng Sa and Trường Sa, including in the mobile miniature.
- **Do** set every word in Be Vietnam Pro and keep tabular figures on.
- **Do** keep one focus ring on the map at a time.
- **Do** honour reduced motion: no postmark press, no typing blink, no transitions.

### Don't:
- **Don't** use cinnabar for send, errors, hover, alerts or decoration; caution and errors speak in ochre (#7a5a0c).
- **Don't** postmark an answer that lacks a checked place and a dated fact.
- **Don't** add a second typeface or a system display face.
- **Don't** perforate anything except the map stamp face.
- **Don't** fall back to a white page with blue bubbles, or a dark neon assistant look.
