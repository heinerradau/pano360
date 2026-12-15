import unittest
from unittest.mock import patch

import cv2 as cv
import numpy as np

import framing


class FramingTests(unittest.TestCase):
    def test_buildings_need_consensus(self):
        self.assertIsNone(framing.building_roll([(1, 8), (2, 9)]))
        self.assertIsNone(framing.building_roll([(5, 6), (-5, 6)] * 5))
        self.assertEqual(framing.building_roll([(-8, 8)] * 6 + [(6, 9)]), -8)

    def test_roll_sign_and_zoom_limit(self):
        im = np.full((480, 270, 3), 255, np.uint8)
        frames = [im] * 12
        with patch.object(framing, 'vertikal_abweichung', return_value=(-8, 10)):
            moves = framing.plan(frames, (270, 480), 24, 'architecture')
            self.assertIsNone(framing.plan(frames, (270, 480), 24,
                                           dict(mode='architecture', max_zoom=1.1)))
        direction = np.array([-np.sin(np.radians(8)), np.cos(np.radians(8))])
        self.assertAlmostEqual((moves[0][:, :2] @ direction)[0], 0, places=5)
        self.assertEqual(cv.warpAffine(im, moves[0], (270, 480)).min(), 255)

    def test_face_centers_eyes_and_rejects_bystander(self):
        faces = [[70, 130, 60, 90, 85, 180, 115, 180]]
        self.assertIsNone(framing.face_point(faces, 270, 480, np.array([240, 180])))
        im = np.zeros((480, 270, 3), np.uint8)
        with patch.object(cv.FaceDetectorYN, 'create') as factory:
            factory.return_value.detect.return_value = (1, faces)
            moves = framing.plan([im]*12, (270, 480), 24, dict(mode='face', model='test'))
        np.testing.assert_allclose(moves[0] @ [100, 180, 1], [135, 160])

    def test_anchor(self):
        image = np.zeros((480, 270, 3), np.uint8)
        rng = np.random.default_rng(42)
        image[120:200, 80:190] = rng.integers(30, 240, (80, 110, 3), dtype=np.uint8)
        frames = [np.roll(image, i, axis=1) for i in range(10)]
        moves = framing.plan(frames, (270, 480), 24,
                             dict(mode='anchor', rect=[.25, .25, .5, 1/6]))
        for i, transform in enumerate(moves):
            np.testing.assert_allclose(transform @ [135+i, 160, 1], [135, 160], atol=.5)

    def test_no_detail_no_correction(self):
        im = np.zeros((480, 270, 3), np.uint8)
        self.assertIsNone(framing.plan([im]*15, (270, 480), 24, 'architecture'))

    def test_timeline(self):
        opts = dict(anchors={'A': dict(mode='anchor'), 'B': dict(mode='face')},
                    timeline=[dict(start=1, end=2, anchor='A', reference_s=.3),
                              dict(start=2, end=3, anchor='B', zoom_to=1.4,
                                   target_x=.4, transition_s=.3)])
        with patch.object(framing, 'plan', side_effect=lambda frames, *args:
                          [np.eye(2, 3) for _ in frames]):
            with patch('builtins.print') as ref:
                result = framing.timeline(range(40), (300, 600), 10, opts, 40, ref)
                ref.assert_called_once_with(13)
        self.assertEqual(len(result), 40)
        self.assertAlmostEqual(result[29][0, 0], 1.4)
        np.testing.assert_allclose(result[29] @ [120, 200, 1], [120, 200])
        np.testing.assert_equal(result[30], np.eye(2, 3))

    def test_reject_overlapping_intervals(self):
        opts = dict(anchors={'A': dict(mode='face')},
                    timeline=[dict(start=0, end=2, anchor='A'),
                              dict(start=1, end=3, anchor='A')])
        with patch.object(framing, 'plan', return_value=None):
            with self.assertRaises(ValueError):
                framing.timeline(range(30), (300, 600), 10, opts, 30, None, lambda _: None)

    def test_building_lock_rejects_lost_features_and_cancels_shake(self):
        opts = dict(mode='architecture', lock_background=True)
        im = np.zeros((480, 270, 3), np.uint8)
        self.assertIsNone(framing.plan([im]*6, (270, 480), 24, opts))
        im[60:205, 40:230] = np.random.default_rng(42).integers(
            0, 256, (145, 190, 3), dtype=np.uint8)
        shifts = [0, 4, 2, -3, 5, 1, -2]
        frames = [np.roll(im, i, axis=1) for i in shifts]
        moves = framing.plan(frames, (270, 480), 24, opts)
        centers = [m @ [135+x, 137, 1] for x, m in zip(shifts, moves)]
        self.assertLess(np.ptp(centers, axis=0).max(), .5)
