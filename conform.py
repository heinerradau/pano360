"""Frame-based hard cuts. A project pairs local proxies with their originals."""
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

import pano360 as pano


def plan(project, master):
    data = json.loads(project.read_text(encoding="utf-8"))
    fps = float(data["fps"])
    if not math.isfinite(fps) or fps <= 0 or not data["shots"]:
        raise ValueError("Provide positive fps and at least one shot")
    w, h = pano.format_groesse(data["format"])
    if not master:
        w, h = (w // 4) * 2, (h // 4) * 2
    if min(w, h) < 2:
        raise ValueError("Invalid output dimensions")
    kind = "original" if master else "proxy"
    sources, shots = {}, []
    for shot in data["shots"]:
        name = shot["source"]
        if name not in sources:
            pair = data["sources"][name]
            if not pair.get(kind):
                raise ValueError(f"{name}: missing {kind}")
            q = pano.Quelle(project.parent / pair[kind])
            if not math.isclose(fps, q.fps, abs_tol=0.0001):
                raise ValueError(f"{name}: expected {fps} fps, got {q.fps}")
            if master and q.packed:
                raise ValueError("A packed LRV is not a master source")
            sources[name] = q
        q = sources[name]
        start, length = shot["in_frame"], shot["frames"]
        if type(start) is not int or type(length) is not int or start < 0 or length < 1:
            raise ValueError("Expected a nonnegative in_frame and positive integer frames")
        if start + length > round(q.dauer * fps):
            raise ValueError(f"{name}: shot exceeds source duration")
        path = pano.deutsch(shot["camera"])
        if not path.get("keyframes"):
            raise ValueError(f"{name}: camera needs keyframes")
        path.update(quelle_ab=start / fps, dauer=length / fps, ton="ohne")
        shots.append((q, path, length, shot.get("mute", False)))
    return fps, w, h, shots, data.get("mix")


def export(project, output, master=False, ss=1):
    if output.suffix.lower() != ".mp4" or output.exists() or ss < 1:
        raise ValueError("Use a new .mp4 output and positive supersampling")
    fps, w, h, shots, mix = plan(project, master)
    preset, crf = ("medium", 17) if master else ("veryfast", 22)
    with tempfile.TemporaryDirectory(prefix="pano360-") as folder:
        root = Path(folder)
        listing = root / "files.txt"
        pcm = root / "audio.pcm"
        count = 0
        with listing.open("w") as playlist, pcm.open("wb") as track:
            for index, (q, path, length, mute) in enumerate(shots):
                clip = root / f"{index}.mp4"
                pano.render(q, path, clip, ss=ss, crf=crf, preset=preset, w=w, h=h)
                video = next(s for s in pano.ffprobe(clip)["streams"] if s["codec_type"] == "video")
                if int(video["nb_frames"]) != length:
                    raise RuntimeError(f"Shot {index}: unexpected frame count")
                playlist.write(f"file '{clip.name}'\nduration {length / fps:.9f}\n")
                # Round at absolute boundaries to avoid drift at fractional rates.
                end = round((count + length) * 48000 / fps) * 4
                if not mix and q.ton and not mute:
                    subprocess.run(["ffmpeg", "-v", "error", "-ss", str(path["quelle_ab"]),
                                    "-i", str(q.path), "-t", str(length / fps), "-map", "0:a:0",
                                    "-ac", "2", "-ar", "48000", "-f", "s16le", "-"],
                                   stdout=track, check=True)
                if not mix:
                    track.truncate(end)
                    track.seek(end)
                count += length
        if mix:
            mix_path = project.parent / mix
            if abs(float(pano.ffprobe(mix_path)["format"]["duration"]) - count / fps) > 1 / fps:
                raise ValueError("Mix duration must match the edit within one frame")
            audio = ["-i", str(mix_path)]
        else:
            audio = ["-f", "s16le", "-ar", "48000", "-ac", "2", "-i", str(pcm)]
        cmd = ["ffmpeg", "-v", "error", "-n", "-f", "concat", "-i", str(listing)]
        cmd += audio + ["-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
                        "-b:a", "192k", "-movflags", "+faststart"]
        # Expose only completed exports, including when a render is interrupted.
        with tempfile.TemporaryDirectory(dir=output.parent) as stage:
            final = Path(stage) / "output.mp4"
            subprocess.run(cmd + [str(final)], check=True)
            os.link(final, output)
