# pano360

**Turn Insta360 X5 360° footage into vertical 9:16 *and* landscape 16:9 videos from the command line, without Insta360 Studio.**

![One Insta360 X5 recording on the High Line, NYC, reframed by pano360 into a little planet, 9:16 and 16:9](docs/pano360-demo.jpg)

*One X5 recording of Heiner Radau drawing on the High Line, NYC: little planet, vertical, zoom into the drawing, landscape. All from the same `.insv`.*

pano360 reads the raw `.insv` files straight from the camera (or any equirectangular `.mp4`) and renders
1080×1920 (or 1920×1080, 1080×1080, 4K …) H.264 clips with a virtual camera move: pan, tilt, roll, zoom, little planet, tunnel transitions.
It stitches the two lenses itself, can level the horizon from the X5's gyro data, stabilize the whole sphere
(FlowState-like) and follow a subject (Deep-Track-like).

Vertical for Reels / TikTok / Shorts, landscape for YouTube, square or 4:5 for the feed: the same camera path
renders every format.

It was built for the Instagram / TikTok / YouTube Shorts videos of travel artist
[Heiner Radau](https://www.heinerradau.de), who draws cities on location and films himself with an X5.
It works for anyone with an X5, and the core needs nothing but Python and ffmpeg.

> Not affiliated with or endorsed by Insta360. "Insta360" and "FlowState" are trademarks of Arashi Vision Inc.

## In the studio: Teterow screen printing

Two finished edits from Heiner Radau’s screen-print studio, shot on an Insta360 X5. The wide frame shows both the artist and the press; the vertical frame brings the moment the screen lifts closer.

| Workshop film · 16:9 | Short · 9:16 |
| --- | --- |
| <a href="https://youtu.be/TtRMLlLTzz8"><img src="docs/examples/teterow/teterow-landscape.jpg" height="240" alt="Landscape frame: Heiner lifts the screen to reveal a Teterow print."></a> | <a href="https://www.youtube.com/shorts/s9ihTUpzhbk"><img src="docs/examples/teterow/teterow-vertical.jpg" height="240" alt="Vertical frame: Heiner raises the screen over the finished print."></a> |
| [Watch *Teterow in Print* (10:31)](https://youtu.be/TtRMLlLTzz8) | [Watch *Deadline Tomorrow. Paper Stuck.* (0:33)](https://www.youtube.com/shorts/s9ihTUpzhbk) |

*The Short link works once YouTube makes the video public.*

pano360 was used to reframe the camera footage without Insta360 Studio; Astra 6.3 edited the videos. The finished examples also use a project-specific workflow for audio and titles. To try the reframing on your own footage, start with the [quick start](#quick-start). [Ideas, bug reports and pull requests are welcome](CONTRIBUTING.md).

## From recording to final cut

| I want to… | Start here |
| --- | --- |
| Inspect a recording and aim the virtual camera | [Quick start](#quick-start) |
| Track a face, lock a sign or switch subjects | [Automatic framing](#automatic-framing-for-one-shot) and [timed targets](#change-subjects-during-a-shot) |
| Level a walking shot or hold a building still | [Camera direction](docs/camera-direction.md) |
| Make a small review copy, then render from the originals | [Proxy-to-master workflow](docs/proxy-to-master.md) and [sample project](examples/edit.json) |
| Direct a film or cut a vertical loop | [Director’s cut](docs/directors-cut.md) and [workshop example](examples/teterow/README.md) |
| Add a moving status band and centered captions | [Optional reel ticker](docs/reel-ticker.md) |

### Edit with an agent

Start with [AGENTS.md](AGENTS.md). Two portable skills describe how to review
a long recording, plan a story and check an export. Open the relevant file in
your editing agent with the repository available as context. For clients that
discover skills in a local skills directory, link the individual folders there
and keep the checkout available for the shared guides.

- [pano360-longform](skills/pano360-longform/SKILL.md) · inventory, evidence,
  chapter structure, shot selection, sound and delivery.
- [pano360-reels](skills/pano360-reels/SKILL.md) · an independent vertical
  story with a hook, payoff, fixed captions and a loop.

Example brief for an agent with local file access:

> Read the long-form skill and the director’s guide. Index the proxies in my
> local shoot folder. Find a visible setback and its resolution. Show the
> operator and the action, preserve the original sound, then render a 16:9
> review cut and give me its source map. Keep everything local.

The [story guide](docs/storytelling.md), [audio guide](docs/audio-and-asmr.md)
and [review checklist](docs/quality-control.md) work for human editors too.
The CLI renders your instructions. No AI account is needed to run it.

### A single edit list for preview and master

Copy [edit.json](examples/edit.json) into a private work directory and replace
the filenames, frame rate, cut points and camera keys. From the repository root:

```sh
python3 pano360.py edit work/edit.json work/preview.mp4
python3 pano360.py edit work/edit.json work/master.mp4 --master
```

The preview uses packed X5 LRV files at half the requested output dimensions.
The master re-renders from the paired originals. Both modes also accept
equirectangular video. Use aligned, constant-rate sources. Cuts can carry
source audio or a separate full-length mix. The [format guide](docs/proxy-to-master.md)
explains lens order, framing, limitations and the finishing pass.

## Features

- **Direct `.insv` rendering**: no 8K intermediate export. Each frame is computed straight from the two fisheye
  streams, so zooms use the full sensor resolution (about 27 px per degree on the X5).
- **Own stitching** with the lens calibration stored in the file, plus a per-recording seam calibration (`seam`).
- **Any format from the same path**: `--format 9:16` (default), `16:9`, `1:1`, `4:5`, `4:3`, `16:9-4k`, `9:16-4k`
  or any `WxH`. `fov` always means the short side of the frame, so a path keeps its framing and sharpness in every
  format; landscape simply shows more to the left and right.
- **Keyframed camera paths** in a small JSON file: yaw / pitch / roll / field of view, with easing per keyframe.
- **Zoom safety**: warns below 24° horizontal FOV and stops below 18° (where the X5 gets visibly soft).
- **Little planet / sphere zoom** (stereographic projection), seamless switching between flat and sphere.
- **Transitions**: hard cut, cross-fade, or a CapCut-style zoom *tunnel*.
- **Handheld feel**: optional natural shake and a "swing" easing with slight overshoot.
- **Templates** with named targets ("artist", "drawing", "place"): describe a whole edit once, reuse it for
  every recording by changing three angles.
- **Horizon from gyro** for normal videos, **horizon from building edges** for timelapses (the X5 stores no
  motion data in timelapses).
- **Full 3D stabilization** from gyro + accelerometer (Mahony filter) and **subject tracking** (OpenCV CSRT),
  which writes a ready-to-render camera path.
- Contact sheets and look-around views to find angles quickly.

## Requirements

- Python 3.9+
- [ffmpeg](https://ffmpeg.org) with the `v360` and `lenscorrection` filters (any recent build)
- [ImageMagick](https://imagemagick.org) (only for contact sheets, `view`)
- For horizon / stabilization / tracking: `numpy`, `opencv-contrib-python`, `telemetry-parser` (see `requirements.txt`)

Tested on macOS (Apple Silicon, uses VideoToolbox decoding) and Linux.

## Installation

```bash
git clone https://github.com/heinerradau/pano360.git
cd pano360

# macOS
brew install ffmpeg imagemagick
# Debian / Ubuntu
sudo apt install ffmpeg imagemagick

# optional, for horizon / stabilization / tracking
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Quick start

```bash
# 1. What is in the file?
python3 pano360.py info VID_20250817_191140_00_018.insv

# 2. Find your angles: contact sheet with a degree grid + 12 flat views
python3 pano360.py view VID_..._018.insv --out look/

# 3. Check one angle as a still (t = seconds, yaw/pitch in degrees, fov = horizontal field of view)
python3 pano360.py frame VID_..._018.insv drawing.png --t 21 --yaw -175 --pitch -33 --fov 45

# 4. Render a camera move
python3 pano360.py render VID_..._018.insv examples/highline_path.json out.mp4

# 4b. The same move as a landscape video for YouTube
python3 pano360.py render VID_..._018.insv examples/highline_path.json out_16x9.mp4 --format 16:9

# 5. Or a whole edit from a template
python3 pano360.py sequence VID_..._018.insv examples/heiner_style_highline.json reel.mp4
```

Each command has a German name too (`sehen`, `bild`, `folge`, `naht`); both work.

| Command | What it does |
|---|---|
| `info FILE` | format, camera, firmware, motion data blocks, calibration, sharpness limits |
| `view FILE [--out DIR] [--times N] [--t S]` | contact sheet (equirect + grid at N moments) and 12 flat views at time S |
| `frame FILE OUT.png --t S --yaw Y --pitch P [--roll R] [--fov F] [--base y,p,r\|imu] [--format 16:9]` | one flat view as a still |
| `render FILE PATH.json OUT.mp4 [--format 16:9] [--crf 17]` | camera move from keyframes (default 9:16, 1080×1920) |
| `sequence FILE TEMPLATE.json OUT.mp4 [--format 16:9]` | several segments with cuts / fades / tunnels |
| `seam FILE.insv [--t S]` | calibrate the stitching seam for this recording, saved as `FILE.kalibrierung.json` |
| `stitch FILE.insv OUT.mp4 [--start S] [--duration D]` | full 7680×3840 equirectangular video (slow) |

## Camera path (JSON)

```json
{
  "source_start": 12.0,
  "duration": 22.0,
  "base": [0, -3, 6],
  "audio": "none",
  "ease": "smooth",
  "keyframes": [
    {"t": 0,    "yaw": 95,   "pitch": 6,   "fov": 80},
    {"t": 5.5,  "yaw": -170, "pitch": -18, "fov": 95},
    {"t": 11.5, "yaw": -182, "pitch": -37, "fov": 34, "ease": "smooth"}
  ]
}
```

| Key | Meaning |
|---|---|
| `source_start` | where in the source the clip starts (seconds) |
| `duration` | clip length (seconds) |
| `keyframes[].t` | time in the output clip |
| `yaw` / `pitch` / `roll` | look left-right / up(+) down(−) / tilt, in degrees |
| `fov` | field of view across the **short side** of the frame (width in 9:16, height in 16:9); zoom is blended logarithmically |
| `format` | `9:16` (default), `16:9`, `1:1`, `4:5`, `4:3`, `16:9-4k`, `9:16-4k` or `WxH`; `--format` on the command line wins |
| `ease` | per keyframe, for the stretch before it: `smooth` (default), `linear`, `in`, `out`, `swing` |
| `base` | `[yaw, pitch, roll]` rotating the whole sphere (horizon), or `"imu"` to use `FILE.horizont.json` |
| `audio` | `original` or `none` |
| `projection` | `flat` (default) or `sg` = stereographic (little planet at pitch −90, fov 260–300) |
| `shake` | natural handheld unrest in degrees, e.g. `0.3` |
| `interp` | `linear` (default) or `lanczos` (a bit crisper for strong zooms, ~2.5× slower) |
| `force_zoom` | `true` to allow a fov below 18° |

The original German key names (`quelle_ab`, `dauer`, `basis`, `ton`, `projektion`, `hand`, …) work as well.

**Finding the horizon** without motion data: render a few `frame`s with `--base 0,P,R` until vertical building
edges are vertical (for example `0,-3,6`), then put that into `base`.

## Templates

A template describes a whole edit with **named targets**. For a new recording you only fill in the angles of the
targets (check them with `frame`) and the `source_start` of the segments.

```json
{
  "targets": {
    "artist":  {"yaw": -170, "pitch": -18, "fov": 90},
    "place":   {"yaw": -180, "pitch": 14,  "fov": 100},
    "drawing": {"yaw": -189, "pitch": -35, "fov": 40}
  },
  "segments": [
    {"name": "hook", "source_start": 5.0, "duration": 3.0, "shake": 0.3,
     "keyframes": [{"t": 0, "target": "artist", "fov": 95},
                   {"t": 3, "target": "artist", "dpitch": -2, "fov": 82, "ease": "linear"}]},
    {"name": "into the drawing", "continue": true, "duration": 1.2,
     "transition": {"type": "tunnel", "duration": 0.45},
     "keyframes": [{"t": 0, "target": "drawing", "fov": 98}, {"t": 0.35, "target": "drawing", "fov": 42, "ease": "out"}]}
  ]
}
```

- `"target": "drawing", "dyaw": 3, "dpitch": -5` instead of absolute yaw/pitch
- `"transition": {"type": "fade" | "tunnel", "duration": 0.4}` into a segment (the tunnel costs ~50 s of rendering per 0.5 s)
- `"continue": true` means the source time runs on seamlessly from the previous segment

`templates/heiner_style.json` is the edit pattern of Heiner Radau's most successful NYC drawing reels, about 18 s in six segments:
selfie hook → sphere zoom out to a little planet and back into the drawing → tunnel → glide over the drawing →
the place from below → fast handheld tilt-pan from the building to the drawing → reveal.
`examples/heiner_style_highline.json` is the same template filled in for one recording.

## Automatic framing for one shot

Set `"framing": "auto"` in a camera path to keep a prominent face centered
with the eyes near the upper third, or level consistent building edges if
there is no reliable face. The camera path selects the initial view. Leave
some space around the subject. Omit framing for intentional pans, planet
effects and other designed moves. Process one uncut shot at a time.

- `"face"` only follows a face. It uses size and proximity, not identity.
- `"architecture"` estimates one residual roll for a near-level street view
  from multiple frames. Add `"lock_background":true` in an architecture
  configuration to track a stationary textured area and reduce jitter.
  See [camera direction](docs/camera-direction.md) for a complete example.
  It does not detect a sea horizon or correct perspective.
- `"framing": {"mode":"anchor","rect":[0.28,0.27,0.47,0.10],"reference_s":0.8,"target_y":0.30}`
  locks a textured region such as a sign. Select its left, top, width and height
  as fractions of the reference frame (default first frame). There is no OCR.
  The example places the center of the region 30% down from the top.

For auto and face, download [OpenCV YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet)
once. Point `PANO360_YUNET` at the local `face_detection_yunet_2023mar.onnx`
or place it in the pano360 cache. The renderer makes no network requests.
All modes require OpenCV and NumPy. They analyze a scaled copy of the flat
render, then resample the full frames with audio copied. This costs a second
encode and crops the image. Unreliable measurements or a required framing
zoom above `max_zoom` (default 1.65) leave the shot alone. Check the result
before publishing, especially for crowds, obstructions and fast motion.

### Change subjects during a shot

Example value of the `framing` field in a 16-second flat shot:

```json
{
  "anchors": {
    "speaker": {"mode": "face"},
    "sign": {"mode": "anchor", "rect": [0.27, 0.26, 0.46, 0.12]}
  },
  "timeline": [
    {"start": 8, "end": 12, "anchor": "speaker", "target_x": 0.5, "target_y": 0.33},
    {"start": 12, "end": 16, "anchor": "sign", "reference_s": 0.5,
     "target_x": 0.5, "target_y": 0.3, "transition_s": 0.45, "zoom_to": 1.15}
  ]
}
```

Times are seconds from the beginning of the rendered shot. Use ordered,
non-overlapping intervals. The reference is relative to the interval start
(12.5 seconds here). Gaps and rejected intervals keep the original view.
Positions are fractions from the left and top. Transition blends from the
previous crop. The zoom is an additional multiplier applied after fitting
the crop, so it may exceed the automatic zoom cap. Keep both subjects within
the initial view, or use spherical keyframes first. Re-select a moving subject
after occlusion. Tracking uses visual features, not semantic object recognition.

## Horizon, stabilization, tracking (`horizont/`)

Needs the Python packages from `requirements.txt`. X5 **timelapses contain no motion data**; use `base` there.

```bash
# Horizon only (pitch/roll per frame from gyro + accelerometer) -> FILE.horizont.json
python3 horizont/horizont.py data FILE.insv
# then in the path: "base": "imu"

# Check: frames every 0.5 s, measures the tilt of vertical edges, reports > 1°
python3 horizont/horizont.py check FILE.insv path.json check/
```

The horizon-only filter uses the IMU timestamps to apply a two-second gravity
correction time constant. It follows turns with the gyro and reduces the effect
of brief accelerations while walking. Sustained acceleration and sensor bias can
still cause tilt. Re-run the data command to update existing sidecars, saving
any manual corrections first. The separate full stabilization filter is unchanged.

Full stabilization and subject tracking:

```bash
# 1. full 3D rotation per frame (world stays still) -> FILE.horizont.json with yaw/pitch/roll
python3 horizont/stabil.py stabilize FILE.insv

# 2. small equirectangular working video of the part you want to track
python3 horizont/stabil.py equirect FILE.insv eq.mp4 --start 0 --duration 12

# 3. look at a stabilized 480×480 crop around the subject and read its box (x,y,w,h) in pixels
python3 horizont/stabil.py crop FILE.insv eq.mp4 crop.png --start 0 --frame 0 --yaw 40 --pitch -10

# 4. track it -> a ready camera path with "base": "imu"
python3 horizont/stabil.py track FILE.insv eq.mp4 tracked_path.json --start 0 --box 210,160,60,140 --yaw 40 --pitch -10

# 5. render
python3 pano360.py render FILE.insv tracked_path.json tracked.mp4
```

Options for `track`: `--target-share 0.42` (subject height as a share of the frame), `--fov-min 62 --fov-max 85`.
`stabil.py offset FILE.insv eq.mp4` measures the gyro/video time offset (0.00 s on the X5), and
`stabil.py residual …` measures the remaining motion of a fixed view in pixels.
Measured on a handheld subway scene: 5.3 px/frame of motion before, 0.9 px/frame after stabilization.

## How it works

1. Each lens: `lenscorrection` (k1, k2 fitted from the Mei/omnidirectional model stored in the file) turns the
   fisheye into an equidistant one that ffmpeg's `v360` understands.
2. The front lens gets a soft circular mask (full up to 86°, zero from 96° off-axis) as alpha channel.
3. Both lenses go through `v360 input=fisheye → output=flat` at 2× the output size, the rear lens with its
   calibrated orientation. The view angles change per frame through `sendcmd`. Front over rear, downscale
   (lanczos) to 1080×1920, x264 CRF 17.
4. Equirectangular sources need only one `v360 input=e → flat`.

Calibration: `kalibrierung_x5.json` holds default values for the X5. `seam` refines them per recording, because
the rear lens position varies by about 1–1.5° depending on the scene (parallax).

### The X5 file format (as far as needed here)

- One file per recording (`VID_…_00_NNN.insv`) with **two HEVC streams of 5632×5632** (one fisheye each), 29.97 fps.
- `.lrv` = low-resolution preview (1664×832, both fisheyes side by side).
- At the end of the file an Insta360 trailer: camera model, firmware, lens calibration (Mei model, xi = 2),
  motion data (gyro / accelerometer), exposure, timestamps.

### Sharpness and zoom

About 27 source pixels per degree after undistortion. Source pixels across the 1080 px short side of the output = fov × 27:
**40° → 1080 (1:1)**, 30° → 810, 24° → 650 (recommended limit), 18° → 490 (visibly soft).
An 8K Studio export has only ~21 px/°, so zoom from the `.insv`, not from an export.

## Limitations

- **Seam parallax**: objects closer than ~1 m (hands, head, table) show double edges at the seam, like with any
  two-lens camera (Studio hides this with optical flow). Plan the path so close things are not exactly at ±90°
  to the side of the lenses. A smooth blend between the separately
  projected views softens the transition. It cannot remove parallax.
- Colours are the camera's raw colours (a bit stronger than Studio); no exposure matching between the lenses.
- Rendering is slow: about 37 s of computing per second of video from `.insv` on an M1 Pro, half that from
  equirect sources, because `v360` rebuilds its remap table for every view change.
- Only the Insta360 X5 is calibrated. Other dual-fisheye cameras probably work after `seam`, but are untested.
- Code comments and internal names are German. Pull requests that translate them are welcome.

## Contributing

Issues and pull requests are welcome: other cameras (X3, X4, ONE RS), optical-flow seam blending, GPU remapping,
a preview UI, translations. See [CONTRIBUTING.md](CONTRIBUTING.md); questions and your own videos go to
[Discussions](https://github.com/heinerradau/pano360/discussions).

## License

[MIT](LICENSE) © 2026 Heiner Radau

For a short architectural shot that should stay still, use
`{"mode":"architecture","lock_background":true,"rect":[0.1,0.12,0.8,0.33]}`.
Choose a normalized rectangle on a fixed facade above traffic. Adjacent-frame
feature tracking corrects translation, rotation and scale together with the
vertical estimate. A failed track or excessive crop returns no plan. Review the
shot and choose another region or cut. Leave locking off for intentional pans.
