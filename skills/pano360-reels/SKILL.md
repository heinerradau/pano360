---
name: pano360-reels
description: Cut a standalone vertical Reel, Short or teaser from 360° material with pano360, including hook, source sound, action framing, captions and a loop.
---
# Vertical 360° editing

Work from the pano360 checkout. Read [the director’s guide](../../docs/directors-cut.md). If a film already exists, reuse its source map, transcript and sound decisions. Return to the original sphere when a center crop would lose the subject.

1. Pick one question and a visible answer. Compare two openings using the same actual source line if the opening is specified. The first frame should work muted. Avoid delaying the action with an identity card.
2. Design a small story. For a roughly 30-second craft short, try 0–2 s stakes, 2–9 s setback, 9–20 s recovery, 20–26 s full result, then a short bridge back to the start. Adapt to the event. Give the payoff enough stillness to read. A longer film can answer a second question.
3. Reframe in 9:16 using [camera direction](../../docs/camera-direction.md). Keep the action clear of the right-hand controls. Show the real object, including its movement into and out of frame. Time captions to spoken phrases. When requested, separate brief editor asides from dialogue using a label and a distinct visual treatment.
4. For a 1080 × 1920 starting layout, center captions on x=540. Keep the final baseline at y=1428 and build the second line upward to y=1344. Start with a text width of 588 px and keep essential header content below y=213. Scale these coordinates for proxies. These are working guides. Test the actual app overlays and device crop. Reframe before moving a caption from shot to shot.
5. Use [the ticker](../../docs/reel-ticker.md) only for a matching brief. Verify the snapshot, units and status colors. Let the top band enter after the hook. Keep important labels stationary with one continuous moving line. Remove it before the final loop when it competes with the image.
6. Reserve the source frames immediately before the opening for the end. Match the view, zoom, movement and sound across the boundary. Do not duplicate the opening frame, add black or reset the atmosphere. Play the last two seconds into the first two, then watch twice uninterrupted. Inspect the final cut using [quality control](../../docs/quality-control.md).
7. Deliver the requested file and any posting draft separately. Record a related-video target if supplied. Keep upload and publication separate from editing.


## Source records and archive
For each delivered edit, save a private source map identifying all original source files,
source frame ranges, camera paths, project/version and associated sound, titles and captions.
Use the frame-based `pano360.py edit` workflow, which writes an adjacent `.sources.json`.
If another render or finishing workflow is used, explicitly document its sources and
dependencies separately; do not imply the automatic map covers those passes. At month end
combine all approved reel, weekly and monthly maps with `pano360.py archive`. Check missing
originals, full paired camera files, finishing assets and two verified copies before any
deletion. A map or file-existence check is not a verified backup. Keep maps private.
