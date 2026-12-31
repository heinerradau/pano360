# One edit, two source sets

Use `edit` for constant-frame-rate cuts, including multiple recordings.
It reuses the same shot list for a preview and a full-size render.
The CLI does not choose the story, transcribe dialogue, author title cards
or publish. Use the [director’s guide](directors-cut.md) for those editing decisions.

Copy [edit.json](../examples/edit.json) into a private work folder.
Replace the example paths and timing. Run from the repository root.

```sh
python3 pano360.py info work/bench.lrv
python3 pano360.py frame work/bench.lrv work/check.jpg --t 1 --yaw 15 --format 16:9
python3 pano360.py edit work/edit.json work/review.mp4
python3 pano360.py edit work/edit.json work/master.mp4 --master
```

## Source contract

- `sources` maps each chosen ID to `proxy` and `original` paths relative
  to the project. Either set may be offline while rendering the other.
  A missing original stops the master. There is no automatic source discovery.
- X5 `.lrv` means a packed side-by-side pair of square fisheyes, rear on
  the left, front on the right. The original uses two square video streams,
  front first. A normal `.mp4` with one stream is equirectangular. Keep the
  correct file extension. Other lens layouts need conversion or calibration.
- Check time zero, midpoint and end on both sources. Match frame rate, orientation,
  exposure, motion and source length. A 2:1 frame shape does not establish
  its projection. The renderer cannot verify that two recordings depict the same take.
- Each lens is corrected and projected separately. A smooth angular mask
  blends the colors in the overlap. Close hands and faces can still show
  parallax. Use `seam` on originals only. Check both versions after changing
  calibration. For IMU views supply a matching time-aligned horizon sidecar
  next to each selected file.
- `fps` is the common source rate. `format` selects master dimensions
  (default example 1920 × 1080). A preview halves each dimension, rounding
  down to even pixels. Use `9:16` for 1080 × 1920. Recheck each target in this view.

## Shot contract

`in_frame` is zero-based. `frames` is a positive count. The end is exclusive.
The first frame of the second shot follows the last frame of the first.
`camera` uses the ordinary [path fields](../README.md#camera-path-json)
including optional `framing`. Keyframe times are seconds from the shot start.
The project controls start, duration, audio and output size. Face and anchor
tracking run again at master resolution, so compare the results.

By default, the assembly takes the corresponding audio from each selected
source. A missing audio stream or a shot with `"mute": true` contributes
silence. To carry an approved sound edit across renders, add a top-level
`"mix": "sound.wav"` covering the entire timeline within one frame.
Use that option for overlapping voices, music or location sound across cuts.
Titles, captions, ticker and grading are separate passes. For template effects
and transitions see [sequence](../README.md#templates).

Use a new MP4 name for every revision. Leave space for temporary shot encodes
and stereo PCM. Increase `--ss` to 2 for extra supersampling at higher cost.
Review the exported frame count, sound sync and lens crossings before delivery.

On macOS, set `PANO360_SOFTWARE_DECODE=1` when VideoToolbox is unavailable.

## Private source maps and archive inventory

A successful `edit` writes `OUTPUT.mp4.sources.json` next to the video. This private
map contains a project snapshot, selected sources and frame ranges, camera paths,
the separate audio mix when specified, and any detected horizon/calibration sidecars.
It records whether the original existed when planned; it does not check file contents
or verify a backup. A proxy export can reference an offline original. Existing maps
are not overwritten.

To gather all maps from daily reels, weekly films and the city film:

```sh
python3 pano360.py archive private/archive-inventory.json private/reel.mp4.sources.json private/film.mp4.sources.json
```

The inventory groups the source paths and ranges used, and flags originals that are
currently unavailable. Include every final edit explicitly: unlisted edits and external
finishing steps cannot be discovered. Independently document any standalone `render`,
`sequence`, additional video, soundtrack, captions, graphics, and camera companion
files. Verify complete original recordings and two independent copies before deleting
anything. This command neither copies nor deletes files. Maps may contain private paths;
keep them outside the public repository.
