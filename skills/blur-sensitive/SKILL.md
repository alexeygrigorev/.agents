---
name: blur-sensitive
description: Blur (crystallize) sensitive details in screenshots - emails, names, phone numbers, tokens, internal notes - the same way Alexey does in Paint.NET (Effects > Distort > Crystallize, cell size 3). Use when the user sends an image and asks to blur, hide, redact, anonymize or crystallize something in it, or when a screenshot going into an article shows personal data.
---

# Blur sensitive details

Alexey hides sensitive details with Paint.NET's Crystallize effect (cell size 3,
quality 2): the area becomes a mosaic of small polygons in the surrounding colors,
so it reads as smudged text rather than a black box. Reproduce that look with
`scripts/crystallize.py`, never with black bars or a Gaussian blur.

## Steps

1. Look at the image (Read it) and decide what to hide. If the user named it, hide
   exactly that. If they only said "blur sensitive stuff", hide: email addresses,
   personal names of people who aren't public guests or the author, phone numbers,
   tokens/keys/IDs that grant access, money amounts in private deals, and internal
   notes about people or deals. Leave product names, public guest names and the UI
   chrome alone unless asked.
2. Get the image size, then pick pixel boxes `x0,y0,x1,y1` around each item. If the
   Read tool shows the image downscaled, it says so ("displayed at WxH, multiply by
   N") - convert coordinates back to the original pixels. Make boxes tight around
   the text (a few px of margin), one box per item or per line.
3. Run, writing to a new file or over the article's copy (keep the user's original
   attachment untouched):

   ```bash
   uv run -q --with pillow --with numpy python -I ~/.claude/skills/blur-sensitive/scripts/crystallize.py \
     IN.png OUT.png --box 565,356,1160,396 --box 565,461,1160,501 \
     --preview /path/to/scratchpad/preview.png
   ```

4. Read the preview and check that nothing hidden is still readable and nothing
   else got covered. Cell size 3 matches Alexey's look and is enough for short
   items (names, emails). For long sentences it can stay partly guessable: use
   `--cell 4` there, and say so.
5. Report which items were hidden and point out anything else sensitive you
   noticed but didn't touch, so the user can decide.

## Notes

- Transparent PNGs are flattened onto white.
- `--seed` makes the mosaic reproducible; change it only if a pattern looks odd.
- Don't put the blurred-out text into captions, alt text or commit messages.
