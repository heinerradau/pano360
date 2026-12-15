"""Optional per-shot framing for flat pano360 renders. No network access."""
import math
import os
import subprocess
from pathlib import Path

import cv2 as cv
import numpy as np
from horizont.remap import vertikal_abweichung


def building_roll(samples):
    """Only trust a persistent cluster of near-vertical lines across frames."""
    angles = [angle for angle, count in samples if angle is not None and count >= 4]
    if len(angles) < max(3, len(samples) * .35):
        return None
    median = np.median(angles)
    inliers = [v for v in angles if abs(v - median) <= 1.5]
    if len(inliers) < .7 * len(angles) or abs(median) > 12:
        return None
    return float(np.median(inliers))


def face_point(faces, width, height, previous=None):
    if faces is None or not len(faces):
        return None
    # Prefer the foreground subject and reject jumps to another passer-by.
    candidates = []
    for x, y, w, h, x1, y1, x2, y2, *_ in faces:
        if w < width * .085 or h < height * .055:
            continue
        eye_y = (y1 + y2) / 2
        point = np.array([x + w / 2, eye_y])
        if previous is not None and np.linalg.norm(point - previous) > width * .22:
            continue
        tilt = math.degrees(math.atan2(y2 - y1, x2 - x1))
        if abs(tilt) < 25:
            score = w / (1 + abs(point[0] / width - .5))
            candidates.append((score, (*point, np.clip(tilt, -10, 10), 1.)))
    return max(candidates, key=lambda a: a[0])[1] if candidates else None


def track_anchor(ref, gray, points, center):
    """Estimate translation, rotation and scale of a user-selected region."""
    if points is None or len(points) < 8:
        return None
    moved, status, error = cv.calcOpticalFlowPyrLK(
        ref, gray, points, None, winSize=(31, 31))
    ok = (status.ravel() > 0) & (error.ravel() < 26)
    if ok.sum() < 8:
        return None
    matrix, mask = cv.estimateAffinePartial2D(
        points[ok], moved[ok], ransacReprojThreshold=2)
    if matrix is None or mask.sum() < max(6, ok.sum() * .6):
        return None
    a, b = matrix[:, 0]
    scale = math.hypot(a, b)
    angle = math.degrees(math.atan2(b, a))
    if not .75 <= scale <= 1.3 or abs(angle) > 15:
        return None
    return (*(matrix @ [*center, 1]), angle, scale)


def plan(frames, size, fps, options, reference=None):
    """Analyze a single continuous shot. Store only small tracking results."""
    cfg = {'mode': options} if isinstance(options, str) else options
    mode = cfg['mode']
    if mode not in ('face', 'architecture', 'auto', 'anchor'):
        raise ValueError('Unknown framing mode: ' + mode)
    width, height = size
    ratio = min(1., 360 / width, 640 / height)
    w, h = round(width * ratio), round(height * ratio)
    detector = None
    if mode in ('face', 'auto'):
        model = cfg.get('model') or os.getenv('PANO360_YUNET')
        if not model:
            from pano360 import CACHE
            model = CACHE / 'face_detection_yunet_2023mar.onnx'
            if not Path(model).is_file():
                raise ValueError('Set PANO360_YUNET to a local YuNet ONNX file')
        detector = cv.FaceDetectorYN.create(str(model), '', (w, h), .65)
    lock = mode == 'architecture' and cfg.get('lock_background', False)
    if mode == 'anchor' or lock:
        x, y, rw, rh = cfg.get('rect', (.1, .12, .8, .33)) if lock else cfg['rect']
        if not (0 <= x < x+rw <= 1 and 0 <= y < y+rh <= 1):
            raise ValueError('rect must fit inside the frame')
        center = ((x + rw/2)*w, (y + rh/2)*h)
    if lock:
        center = (w/2, h/2)
    rows, edges, previous = [], [], None
    for i, frame in enumerate(frames):
        small = cv.resize(frame, (w, h), interpolation=cv.INTER_AREA)
        row = None
        if mode in ('architecture', 'auto') and i % max(1, round(fps/8)) == 0:
            edges.append(vertikal_abweichung(small, min_len=h*.1, grenze=18))
        if detector is not None:
            row = face_point(detector.detect(small)[1], w, h, previous)
            if row is not None:
                previous = np.array(row[:2])
        if mode == 'anchor' or lock:
            gray = cv.cvtColor(small, cv.COLOR_BGR2GRAY)
            if i == 0:
                ref = gray if lock or reference is None else cv.cvtColor(
                    cv.resize(reference, (w, h), interpolation=cv.INTER_AREA), cv.COLOR_BGR2GRAY)
                mask = np.zeros_like(gray)
                mask[round(y*h):round((y+rh)*h), round(x*w):round((x+rw)*w)] = 255
                points = cv.goodFeaturesToTrack(ref, 150, .01, 5, mask=mask)
            if lock:
                # Match adjacent views to avoid confusing repeated windows
                # when the camera travels several feature periods.
                if i == 0:
                    cumulative = np.eye(3)
                    row = (*center, 0., 1.)
                    lost = False
                elif not lost:
                    match = track_anchor(ref, gray, points, center)
                    if match is None:
                        lost = True
                    else:
                        x1, y1, angle, scale = match
                        step = cv.getRotationMatrix2D(center, -angle, scale)
                        step[:, 2] += np.array([x1, y1]) - center
                        cumulative = np.vstack((step, [0, 0, 1])) @ cumulative
                        a, b = cumulative[:2, 0]
                        row = (*(cumulative[:2] @ [*center, 1]),
                               math.degrees(math.atan2(b, a)), math.hypot(a, b))
                ref = gray
                points = cv.goodFeaturesToTrack(ref, 150, .01, 5, mask=mask)
            else:
                row = track_anchor(ref, gray, points, center)
        rows.append(row)
    if not rows:
        raise ValueError('Empty video')
    if lock and lost:
        return None
    valid = [i for i, row in enumerate(rows) if row is not None]
    # Do not freeze the crop on a missing subject for a long stretch.
    gaps = np.diff([-1, *valid, len(rows)]) - 1
    if len(valid) < max(3, len(rows)*.7) or max(gaps) > max(2, fps*.5):
        roll = building_roll(edges)
        if roll is None or abs(roll) < .25:
            return None
        rows = [(w/2, h/2, -roll, 1.)] * len(rows)
        mode = 'architecture'
    else:
        samples = np.array([rows[i] for i in valid])
        rows = np.column_stack([np.interp(np.arange(len(rows)), valid, col)
                                for col in samples.T])
        if lock:
            # Per-frame alignment is relative to the reference, whereas the
            # vertical edge estimate describes the median pose of the shot.
            rows[:, :2] += np.array(center) - np.median(rows[:, :2], axis=0)
            rows[:, 3] /= np.median(rows[:, 3])
            rows[:, 2] -= np.median(rows[:, 2]) + (building_roll(edges) or 0.)
        elif mode != 'anchor':
            rows = cv.GaussianBlur(rows, (1, 0), sigmaX=max(1., fps*.09))
    target = .5 if mode == 'architecture' else float(cfg.get('target_y', 1/3))
    target_x = .5 if mode == 'architecture' else float(cfg.get('target_x', .5))
    if not (0 < target < 1 and 0 < target_x < 1):
        raise ValueError('target_x and target_y must be between zero and one')
    # One zoom for the entire shot avoids crop pumping and black corners.
    dst = np.array([width*target_x, height*target])
    corners = np.array([[0, 0], [width, 0], [0, height], [width, height]])
    zoom = 1.
    transforms = []
    for x, y, tilt, scale in rows:
        src = np.array([x*width/w, y*height/h])
        if np.any(src <= 1) or np.any(src >= np.array(size)-1):
            return None
        rotation = cv.getRotationMatrix2D((0, 0), float(tilt), 1/scale)[:, :2]
        offsets = (corners - dst) @ np.linalg.inv(rotation).T
        limits = np.where(offsets < 0, src-1, np.array(size)-1-src)
        zoom = max(zoom, float(np.max(abs(offsets)/limits)))
        transforms.append((rotation, src))
    if zoom > cfg.get('max_zoom', 1.65):
        return None
    return [np.column_stack((zoom*r, dst - zoom*r@src)) for r, src in transforms]


def timeline(frames, size, fps, options, count, reference_at, log=print):
    """Use shot-local seconds. Unscheduled intervals retain the original view."""
    from itertools import islice
    frames = iter(frames)
    identity = np.eye(2, 3)
    result = [identity] * count
    cursor = 0
    for cue in options['timeline']:
        start, end = (round(float(cue[key]) * fps) for key in ('start', 'end'))
        if not cursor <= start < end <= count:
            raise ValueError('Framing intervals must be ordered, disjoint and inside the shot')
        cfg = dict(options['anchors'][cue['anchor']])
        for key in ('target_x', 'target_y', 'reference_s', 'max_zoom'):
            if key in cue:
                cfg[key] = cue[key]
        reference = None
        if 'reference_s' in cfg:
            ref = start + round(float(cfg['reference_s']) * fps)
            if not start <= ref < end:
                raise ValueError('reference_s is relative to the tracking interval')
            reference = reference_at(ref)
        for _ in islice(frames, start - cursor):
            pass
        moves = plan(islice(frames, end - start), size, fps, cfg, reference)
        cursor = end
        if moves is None:
            log(f"Insufficient evidence for {cue['anchor']} at frame {start}")
            continue
        if len(moves) != end - start:
            raise ValueError('Truncated shot')
        # Zoom around the intended destination. Enlarging keeps corners in bounds.
        zoom = float(cue.get('zoom_to', 1))
        if not math.isfinite(zoom) or zoom < 1:
            raise ValueError('zoom_to must be a finite magnification of at least one')
        center = np.array(size) * [cfg.get('target_x', .5), cfg.get('target_y', 1/3)]
        if cfg['mode'] == 'architecture':
            center = np.array(size) / 2
        fade = min(len(moves), round(float(cue.get('transition_s', 0)) * fps))
        if fade < 0:
            raise ValueError('Negative transition')
        previous = result[start - 1] if start else identity
        for i, move in enumerate(moves):
            u = i / max(1, len(moves) - 1)
            factor = 1 + (zoom - 1) * u*u*(3 - 2*u)
            matrix = move * factor
            matrix[:, 2] += (1 - factor) * center
            if i < fade:
                # Blend source coordinates so every sampled corner stays inside.
                x = (i + 1) / fade
                a = x*x*(3 - 2*x)
                matrix = cv.invertAffineTransform(
                    (1-a)*cv.invertAffineTransform(previous) + a*cv.invertAffineTransform(matrix))
            result[start + i] = matrix
    return result


def apply(video, output, fps, options, crf, preset, log=print):
    """Read the rendered video twice, preserving its audio and frame count."""
    import shutil
    cap = cv.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError('Cannot open rendered video')
    size = int(cap.get(cv.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv.CAP_PROP_FRAME_HEIGHT))
    try:
        def images():
            while True:
                ok, frame = cap.read()
                if not ok:
                    return
                yield frame
        def reference_at(index):
            reader = cv.VideoCapture(str(video))
            try:
                reader.set(cv.CAP_PROP_POS_FRAMES, index)
                ok, image = reader.read()
                if not ok:
                    raise ValueError('Anchor reference outside video')
                return image
            finally:
                reader.release()

        if isinstance(options, dict) and 'timeline' in options:
            count = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
            moves = timeline(images(), size, fps, options, count, reference_at, log)
        else:
            reference = None
            if isinstance(options, dict) and 'reference_s' in options:
                reference = reference_at(round(fps * options['reference_s']))
            moves = plan(images(), size, fps, options, reference)
    finally:
        cap.release()
    if moves is None:
        log('No reliable framing correction within zoom limit, keeping original')
        shutil.copyfile(video, output)
        return
    args = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24',
            '-s', '%dx%d' % size, '-r', str(fps), '-i', '-', '-i', str(video),
            '-map', '0:v', '-map', '1:a?', '-c:a', 'copy', '-c:v', 'libx264',
            '-crf', str(crf), '-preset', preset, '-pix_fmt', 'yuv420p',
            '-movflags', '+faststart', str(output)]
    cap = cv.VideoCapture(str(video))
    try:
        log(f'Applying framing to {len(moves)} frames')
        with subprocess.Popen(args, stdin=subprocess.PIPE) as proc:
            for matrix in moves:
                ok, image = cap.read()
                if not ok:
                    raise ValueError('Incomplete second video pass')
                proc.stdin.write(cv.warpAffine(image, matrix, size, flags=cv.INTER_CUBIC).tobytes())
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, args)
    finally:
        cap.release()
