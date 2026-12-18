# GitBall / Relay

**GitBall. Sports, for everyone.**

These are the stable Relay assets selected after [the identity studies](concepts/README.md). Use the appropriate surface variant instead of recolouring an embedded copy. The marks and letters are original editable outlines; no fonts, photographs, SVG scripts, external resources, or third-party marks are required.

| Use | On light | On dark |
| --- | --- | --- |
| Header, broadcast byline | [Wordmark](gitball-wordmark-light.svg) | [Wordmark](gitball-wordmark-dark.svg) |
| Standalone mark, 24 px and larger | [Mark](gitball-mark-light.svg) | [Mark](gitball-mark-dark.svg) |
| Icon at 16–20 px | [Micro](gitball-micro-light.svg) | [Micro](gitball-micro-dark.svg) |
| Profile, avatar or watermark mockup | [Avatar SVG](gitball-avatar-light.svg) · [256px PNG](gitball-avatar-light.png) | [Avatar SVG](gitball-avatar-dark.svg) · [256px PNG](gitball-avatar-dark.png) |

The filename describes the **surface**, not the ink. On light use violet `#5820C0` (reference surface `#FFFFFF`); on dark use pale violet `#EEE6FF` (reference surface `#140D20`). Each wordmark already includes the G: never combine it with a separate icon. Keep the outline proportions and unboxed negative space. Start with a 120 px wordmark width and at least the width of its uppercase stroke in clear space beyond its view box. If it competes with the score, use the standalone mark, not a smaller wordmark. At 16–20 px, the heavier micro has no dot and should be used instead of downsampling the standard mark.

- The SVGs include a title and description. For an external image put `alt="GitBall"` on the host image, or use empty alt text when adjacent text already gives the name. Use an explicit `aria-label` on a button that shows only the mark. Do not append the tagline to each graphic by default; where needed, display exactly **Sports, for everyone.**
- Load SVGs as packaged assets. If rendering to a single shareable SVG, import only the known versioned asset at build time, with preserved geometry and collision-free IDs. Do not accept the asset path, its contents, or fill colours from event payloads. The mark SVGs are intentionally transparent; the avatar SVGs have a stable solid field for app and messaging profiles.
- These assets do not change runtime defaults or assert acceptance by any app store or messaging client. Typography choices for data and headlines are in the larger design system, not embedded in this brand directory.

## Export and verify

From the repository root with Inkscape and Python 3:

```sh
for surface in light dark; do
  inkscape "design/brand/gitball-avatar-$surface.svg" --export-width=256 \
    --export-filename="design/brand/gitball-avatar-$surface.png"
  inkscape "design/brand/gitball-micro-$surface.svg" --export-width=16 \
    --export-filename="design/brand/gitball-favicon-$surface-16.png"
done
python3 design/brand/verify.py
```

Inspect the exported files at 100%, and mask the avatar to a circle to check its outer contour. The [refinement proof](concepts/relay-refinement.png) shows both lockups and square icons at 16, 24 and 40 px. The verifier checks exact outline reuse, metadata, contrast and expected export dimensions; it does not replace a visual check.
