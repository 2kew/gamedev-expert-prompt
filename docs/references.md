# Reference finder

Open [Reference finder](../references/index.html) in the extracted folder. Search for **Fallout 4**, **Hit pause** or a term from the [field guide](../index.html). Select **Include** on a cited example to add its game, scope, location and link to a Markdown brief. A search alone leaves the Light Lab demo out of the brief. Following a citation opens an external site.

## Compare two views

1. Choose or drop a local screenshot or muted video up to 250 MB. Use a browser-decodable PNG, JPEG, WebP, BMP, MP4, MOV or WebM with a drawable image or video track. For a second file, choose **Add B**. On an occupied pair, drop a single file and choose its destination. Cancel or a failed decode keeps the last complete pair.
2. For one recording, scrub or enter seconds and press Enter. **Pin frame to A** keeps a still and leaves the live clip in B. On a pair, pinning replaces the opposite slot. **Swap A and B** reverses the sign of B minus A. Only views from the same recording and pin get temporal readings. A separately loaded file has independent provenance even if you chose the same file twice.
3. Drag on a frame or open **Compare a region** and enter X, Y, width and height as percentages. X and Y start at the top left. The same region applies to both views. When dimensions differ, inspect the centered overlap before confirming. It trims the wider region to the narrower aspect. It cannot register objects for you. Different framing can look like a change.
4. Choose **Difference** to see the hatched mask. The readings include each source's measured area and rectangle, grid size and the percentage of grid samples with an absolute brightness change above 10 percentage points. Color changes with equal brightness can disappear from the mask.
5. For a single clip or a clip and its pin, use **Mark in** and **Mark out** at the current time, then **Sample range**. Select any thumbnail or use **Previous sample** and **Next sample**. Up to 12 equally spaced requests yield a table of changes from the preceding sample. Times are browser media positions. Close seeks can repeat an image and brief events can fall between samples. Canceling or changing the range, region or source stops the run. Earlier completed results stay labeled by revision. Superseded results are excluded from new captures.

## Read the evidence

The viewer fits the entire source without including viewer padding. It uses a common grid limited by the smaller available crop and 320 pixels on the longest side, rounded to whole samples. Video previews and pins use a working copy up to 2048 pixels on the longest side. Range analysis draws directly from the decoder. Small differences from resampling are possible. Strip thumbnails are at most 160 pixels on the longest side.

- Luma weights display RGB by 21.26%, 71.52% and 7.22%. Contrast is its standard deviation. Saturation averages RGB range divided by maximum channel. Edges average absolute luma differences between neighbors. The six largest RGB groups give the palette.
- The histogram counts ten equal luma bins from dark to light. Near white exceeds 93%. Potential shadow and highlight clipping use ≤2% and ≥98%. Flat painted areas can also hit those thresholds. Edge direction estimates the strongest tangent clockwise from horizontal in 15° bins. A direction needs over 15% of the total edge weight and a lead of more than 10% over the next bin. Otherwise the direction appears as a dash. A possible cut or flash takes precedence over automatic exposure in the suggestions.
- The motion estimate compares textured 7 × 7 patches over up to ±10 grid pixels. Six or more reliable matches with at least 65% agreeing within one pixel suggest a shared shift. Positive X moves right and positive Y moves down. A scrolling layer can resemble camera travel. Stable scenery around an isolated change favors subject motion, a light or an overlay.
- A possible cut requires over 65% changed area plus a mean absolute residual over 15 points after removing mean shift, or a mean jump over 50 points with that same area threshold. A coherent pan suppresses the cut flag. Flashes, compression, tiny crops and exposure changes can confound the estimate.

Choose a visual cue to compare explanations. For a halo, compare bloom with surface emission. For a sliding foot, check whether the background travels with it. Use **Experiment** to try the matching [Visual Lab](../labs/index.html). Pixels alone cannot identify a game, shader or implementation.

## Keep or export

Changing the frame, pin, source, region or cue clears dependent technique choices. **Include measurement snapshot** keeps an independent copy of the current numeric evidence, selected cue and completed current range in this tab. **Clear all** releases media, pins and live measurements. Explicit snapshots and citations remain until removed or the page reloads. After reload, reselect local media.

**Download brief** and **Download Codex analysis prompt** create local Markdown files with measurements, selected items and your notes. They omit media, paths and filenames. Review any private text you typed. Only **Optional media export → Save contact sheet PNG** downloads pixels, using the current measured crops and current range thumbnails. Review the image before sharing it. Nothing is uploaded or sent to an agent.

For integration, `window.referenceEvidence()` returns a fresh array of explicitly included sample items with session IDs, schema revision 1, normalized rectangles, source dimensions and kinds, media times, grid, cues, measurements with units and any completed range. It excludes image buffers, file metadata and notes. The parent application owns transport and persistence.
