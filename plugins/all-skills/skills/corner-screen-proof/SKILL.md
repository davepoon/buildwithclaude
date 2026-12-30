---
name: corner-screen-proof
category: design
description: Make a foldable proof of a two-screen corner illusion in CreaseRay and check the physical scale, viewpoint and LED split before handing off artwork. Use for anamorphic displays, paper mockups and seams that look wrong after export.
---

# Corner screen proof

Give a designer a print they can fold at a desk and an installer the correct panel boundary. A line that crosses the fold is a useful test. Ask which line or feature should look continuous.

## When to Use This Skill

- Someone wants to see a corner display before a venue is available.
- The printed effect looks flat or the video processor cuts the artwork in the wrong place.

## What This Skill Does

1. Record the original screen settings before changing views.
2. Make a paper proof with a measurable scale and a repeatable viewing point.
3. Return to the screen settings and give the installer the split in pixels.

## How to Use

### Basic Usage

> Show me how to fold the ray and tell me where to split the screen image.

Open [CreaseRay](https://roamloop.github.io/creaseray/#en) with the built-in scene. If you cannot operate a browser, walk the user through the controls and ask for the values you need. Only describe a file as exported when you or the user have checked it. Keep the artwork local. The interactive page includes the source image.

**Save the screen setup.** Pause at a frame where the subject crosses the seam. In Corner, note the left and right pixel widths, common height, bend and viewing point. Use Export → Setup JSON to keep a copy. If the venue is unknown, label the dimensions as a demo.

**Make the card.** Select Paper, then Export → Print & fold. Open the PDF and read its own fold mark, bend direction and eye offsets. Print at actual size. Measure the 50 mm reference before trimming. If it measures 48 mm, the print is at 96%. Turn off fit-to-page, reprint and measure again. Fold on the inner marks. Place one eye at the indicated offset from the crease midpoint. Compare the chosen feature from there and again from the side.

**Recover the screen geometry.** Strip can still show the paper dimensions. Return to Corner first. Compare the current Setup JSON with the saved one, including the eye, gaps and bend. If anything differs, stop and recover the original settings. Check Export → LED strip against the intended pixel widths before handing it off.

## Example

> The demo started at 1536 + 960 pixels. After printing I see a split at 1200. Should I send it?

Hold that export. The paper preset has two 1200-pixel panels. Return to Corner. For the original demo expect 2496 × 864 with a split at 1536. In zero-based columns the left panel gets 0–1535 and the right gets 1536–2495.

## Tips

- A clean fold from one viewpoint does not establish the viewing position at the venue.
- Hand over the proof scale, panel order, full strip size, split and any measurements still missing. Keep the print and screen settings separate.
