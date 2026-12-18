"""Small end-to-end fixtures with distinguishable front and rear lenses."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import conform
import pano360 as pano


def ff(*args):
    return subprocess.check_output(["ffmpeg", "-v", "error", *map(str, args)])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed")
class EditTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        cache = patch.object(pano, "CACHE", self.root)
        cache.start()
        self.addCleanup(cache.stop)
        self.project = self.root / "project.json"
        self.data = json.loads((pano.HIER / "examples/edit.json").read_text())
        self.data["format"] = "320x180"
        self.data["shots"] = [
            {"source": "bench", "in_frame": i * 6, "frames": 6,
             "camera": {"keyframes": [{"t": 0, "yaw": angle, "fov": 65}]}}
            for i, angle in enumerate([0, 180, 90])]
        self.project.write_text(json.dumps(self.data))
        for master in (False, True):
            maps = (["-map", "0:v", "-map", "1:v"] if master else
                    ["-filter_complex", "[1:v][0:v]hstack[s]", "-map", "[s]"])
            ff("-f", "lavfi", "-i", "color=red:s=128x128:r=24:d=1",
               "-f", "lavfi", "-i", "color=blue:s=128x128:r=24:d=1",
               "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
               *maps, "-map", "2:a", "-c:v", "libx264", "-c:a", "aac",
               "-f", "mp4", self.root / ("bench.insv" if master else "bench.lrv"))

    def test_roundtrip(self):
        for master in (False, True):
            path = self.root / f"{master}.mp4"
            conform.export(self.project, path, master)
            video, audio = pano.ffprobe(path)["streams"]
            self.assertEqual(int(video["nb_frames"]), 18)
            self.assertEqual(video["width"], 320 if master else 160)
            self.assertAlmostEqual(float(audio["duration"]), .75, delta=.024)
            rgb = ff("-i", path, "-vf", "crop=4:4,scale=1:1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
            self.assertGreater(rgb[0], 200)
            self.assertGreater(rgb[6*3+2], 200)
            self.assertGreater(min(rgb[12*3], rgb[12*3+2]), 15)
            with self.assertRaises(ValueError):
                conform.export(self.project, path)

    def test_master_never_falls_back_to_proxy(self):
        del self.data["sources"]["bench"]["original"]
        self.project.write_text(json.dumps(self.data))
        with self.assertRaisesRegex(ValueError, "missing original"):
            conform.plan(self.project, True)

    def test_bad_timing(self):
        for fps, frames in [(30, 2), (24, 50), (24, 0)]:
            self.data["fps"] = fps
            self.data["shots"][0]["frames"] = frames
            self.project.write_text(json.dumps(self.data))
            with self.assertRaises(ValueError):
                conform.plan(self.project, False)
