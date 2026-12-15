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
