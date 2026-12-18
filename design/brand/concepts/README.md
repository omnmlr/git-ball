# GitBall identity studies

Three directions, not three colourways. Each lockup is built from editable SVG paths, not a typed font or an imported mark. The capital **G** is deliberately wider and optically taller; the lighter lettering preserves the exact **GitBall** casing. All assets in this directory are **candidates**, not a launch approval. The tagline remains “Sports, for everyone.”

![Three GitBall lockups in light and dark with 16, 24 and 40 pixel marks](contact-sheet.png)

| Direction | Construction | Trade-off |
| --- | --- | --- |
| **Touchline** | One continuous rounded silhouette, with a directional cut in the upper touchline. | Strong at favicon and watermark sizes, but the silhouette alone carries less of GitBall’s sports-intelligence story. |
| **Floodlight** | Faceted, chamfered letter with squared lettering and a compact high-impact contour. | The boldest option for an editorial graphic, but the most likely to read as esports if the rest of the design is sharp. |
| **Relay** | A passing point and lane inside an open G, paired with a rounder lockup. | The clearest connection to motion, sport and data. The node is secondary at 16 px; the contour must still read without it. |

**Recommendation: Relay.** It has an identifiable silhouette, an ownable detail, and avoids making the whole wordmark as loud as the mark. Touchline is the simpler fallback if Relay is too fine in a real header or one-colour watermark. Use spacing rather than decorative lines around either.

## Reference and critique

- [UEFA's official Champions League identity](https://www.uefa.com/news-media/news/0290-1badd36e73b2-c3e5755b7fae-1000--uefa-unveils-new-uefa-champions-league-brand-identity/) illustrates how a single compact mark earns recognition across media. No starball proportions or shapes were reused.
- [FotMob](https://www.fotmob.com/) is a reference for prioritizing immediate sports information; the logo shouldn't fight the score.
- [Agent Extensions](https://github.com/omnmlr/agent-extensions) provides a related reference for disciplined purple accents and white space, not for letterform or icon copying.
- [Impeccable critique](https://impeccable.style/docs/critique/) and [typeset](https://impeccable.style/docs/typeset/) guided the focal-point, density, and visual-role check. The initial Touchline drawing had an unintended seam in the cut; the production candidate path is now continuous.

Review the raster at 100%: all marks are shown at 16, 24, and 40 px canvas sizes, and the lockups are shown dark on white and purple-white on near-black. These are rendered physical-pixel comparisons, not a viewport or installed app test. Verify the selected mark again in its design-system application before replacing an existing asset.

To regenerate locally: `inkscape contact-sheet.svg --export-type=png --export-filename=contact-sheet.png`. Only the contact-sheet labels use a system font; the logos themselves are outlined vectors. No third-party visual assets are bundled here.

## Relay optical refinement

![Refined Relay lockups and matching square standard and micro artworks](relay-refinement.png)

The original corners were too close to a geometric token design. The refined path softens both sides while retaining one directional entry into the curved silhouette. The square icon has no badge, ring, gradient, or secondary decoration. Use the dotted variant when the passing point is legible; prefer the thickened, node-free micro artwork at 16–20 px. Consider edges critically against actual avatar crops before picking a production variant.
