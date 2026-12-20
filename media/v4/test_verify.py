"""Regression checks for incomplete captures, wrong routing stages and stale frames."""

import itertools
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import film
import numpy as np
import verify


class CaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.refs, cls.changed, cls.traces = verify.capture_references()

    def compare(self, tag, sample):
        x, y, expected = self.refs[tag]
        h, w = expected.shape
        screen = np.zeros((1080, 1920), np.uint8)
        screen[y : y + h, x : x + w] = sample
        verify.capture_error(screen, tag, self.refs[tag], self.changed, self.traces, 0)

    def test_originals_and_upper_right_crops(self):
        for tag, (_, _, image) in self.refs.items():
            with self.subTest(tag=tag):
                self.compare(tag, image)
                h, w = image.shape
                crop = cv2.resize(image[: h // 2, w // 2 :], (w, h))
                self.assertRaises(AssertionError, self.compare, tag, crop)

    def test_missing_edges(self):
        edges = (np.s_[:32], np.s_[-32:], np.s_[:, :32], np.s_[:, -32:])
        for tag, (_, _, image) in self.refs.items():
            for edge in edges:
                with self.subTest(tag=tag, edge=edge):
                    damaged = image.copy()
                    damaged[edge] = 235 if tag in self.traces else 0
                    self.assertRaises(AssertionError, self.compare, tag, damaged)

    def test_wrong_routing_stage(self):
        for expected, actual in itertools.permutations(self.traces, 2):
            with self.subTest(expected=expected, actual=actual):
                self.assertRaises(AssertionError, self.compare, expected, self.refs[actual][2])


class FrameTests(unittest.TestCase):
    def test_partial_render_does_not_use_old_files(self):
        self.addCleanup(film.frame_dirs.cache_clear)
        with tempfile.TemporaryDirectory() as tmp, patch.object(film, "B", Path(tmp)):
            for folder in ("frames", "board-optix", "optix"):
                (film.B / folder).mkdir()
            (film.B / "board-optix/trail-0002.png").touch()
            (film.B / "optix/trail-0265.png").touch()
            (film.B / "frames/trail-0001.png").touch()
            film.frame_dirs.cache_clear()
            self.assertTrue(film.fnum(1).is_file())
            self.assertFalse(film.fnum(2).is_file())
            self.assertFalse(film.fnum(265).is_file())


if __name__ == "__main__":
    unittest.main()
