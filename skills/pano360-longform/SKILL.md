---
name: pano360-longform
description: Plan, reframe, assemble and review a long-form film from extended 360° recordings using pano360. Use for documentary days, workshop sessions or landscape edits.
---
# Long-form 360° editing

Work from the pano360 checkout. Read [the shared director’s guide](../../docs/directors-cut.md) and use the requested language, duration and delivery format.

1. Pair proxies with originals, cover all parts and reuse available timecoded transcripts. Start with sparse multidirectional samples. Revisit action changes and quiet stretches. Log unseen ranges and uncertain facts.
2. Propose two internal story outlines grounded in footage. Choose one by testing goal, change and visible payoff. In the first minute establish the question. Use the brief for duration. A 10–15 minute target is useful for a dense day, but never invent material to fill it.
3. Build a paper edit with source ID, in/out frames, direct quote, picture action, target, transition, audio lead or tail and story purpose. Check changes in paper, tools, lighting or geography at each cut. Preserve chronology where it affects meaning.
4. Give each chapter a short action-led title. Build a reusable transition from the subject’s motion or materials. Keep number, type, color and timing consistent. Let important sounds finish before a chapter change. Record chapter times after picture lock.
5. For speech and demonstrations follow [camera direction](../../docs/camera-direction.md). Move attention from face to action. Preserve a whole process cycle at real speed, then compress repetitions. Follow [the sound pass](../../docs/audio-and-asmr.md).
6. Assemble the [proxy edit and master](../../docs/proxy-to-master.md) as requested. For the review, identify the three weakest moments and retest the fixes using [quality control](../../docs/quality-control.md). Save a source map so a later short can use the sphere directly. Only make additional versions requested by the user.

## Source records and archive
For each delivered edit, save a private source map identifying all original source files,
source frame ranges, camera paths, project/version and associated sound, titles and captions.
Use the frame-based `pano360.py edit` workflow, which writes an adjacent `.sources.json`.
If another render or finishing workflow is used, explicitly document its sources and
dependencies separately; do not imply the automatic map covers those passes. At month end
combine all approved reel, weekly and monthly maps with `pano360.py archive`. Check missing
originals, full paired camera files, finishing assets and two verified copies before any
deletion. A map or file-existence check is not a verified backup. Keep maps private.
