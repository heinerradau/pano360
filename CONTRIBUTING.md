# Contributing to pano360

Thanks for wanting to help! pano360 started as a tool for one artist's travel videos and is now open for everyone
who films with an Insta360 X5 (or another dual-fisheye 360° camera).

## Ways to help

- **Try it on your footage** and open an issue if something looks wrong (seam, horizon, colours, crashes).
  Screenshots made with `pano360.py frame` or `view` help a lot.
- **Other cameras**: X3, X4, ONE RS, Qoocam, GoPro Max … Each needs a calibration file like
  `kalibrierung_x5.json`. `pano360.py seam FILE` gets you most of the way.
- **Ideas we would love to see**: optical-flow seam blending, faster GPU remapping, a small preview UI for
  picking keyframes, exposure matching between the lenses, translations of the German code comments.
- **Templates**: share your own edit patterns in `templates/` (with a short description in `title`/`notes`).

## Ground rules

- Please do **not** commit footage, personal paths or credentials. `.gitignore` already blocks video and image files.
- Keep `pano360.py` free of extra dependencies (standard library + ffmpeg). Heavier things (numpy, OpenCV) belong in `horizont/`.
- New JSON keys: add an English name and, if you like, map it in `EN_KEYS` in `pano360.py`.
- One topic per pull request, with a short description of what you tested and on which camera / OS.

## Development

```bash
git clone https://github.com/heinerradau/pano360.git && cd pano360
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt

# a synthetic equirectangular test video, no camera needed
ffmpeg -f lavfi -i testsrc2=s=2048x1024:r=30:d=10 -c:v libx264 test_eq.mp4
python3 pano360.py frame test_eq.mp4 t.png --t 2 --yaw 30 --fov 60 --format 16:9
python3 pano360.py render test_eq.mp4 examples/highline_path.json t.mp4 --ss 1
```

Questions and show-and-tell go to [Discussions](https://github.com/heinerradau/pano360/discussions).

By contributing you agree that your contribution is licensed under the [MIT License](LICENSE).
