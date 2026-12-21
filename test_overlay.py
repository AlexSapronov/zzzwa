import json
import unittest

import numpy as np

from overlay import CFG
from tracker import Tracker
from vision import create, Icon


class VisionTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.zeros((90, 320, 3), np.uint8)
        self.frame[22:36, 20:33] = (230, 160, 10)
        self.frame[26:31, 24:29] = 0
        data = create(self.frame, (19,21,16,16), "icon")
        self.icon = Icon(json.loads(json.dumps(data)))

    def test_move_and_expire(self):
        frame = np.roll(self.frame, 140, axis=1)
        self.assertFalse(self.icon.scan(frame)[0])
        active, score, pos = self.icon.scan(frame)
        self.assertTrue(active)
        self.assertEqual(pos, (159,21))
        self.assertGreater(score, .99)
        blank = np.zeros_like(frame)
        self.assertTrue(self.icon.scan(blank)[0])
        self.assertFalse(self.icon.scan(blank)[0])

    def test_color_and_wrong_row(self):
        for frame in (self.frame[:,:,::-1].copy(), np.roll(self.frame,42,axis=0)):
            for _ in range(3):
                self.assertFalse(self.icon.scan(frame)[0])

    def test_bad_crop(self):
        with self.assertRaises(ValueError):
            create(self.frame,(0,0,15,15),"flat")
        with self.assertRaises(ValueError):
            self.icon.scan(self.frame[:40])


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.t = Tracker(CFG)
        self.t.sample(set(), False, 0)

    def test_hold(self):
        self.t.sample({"RT"}, False, 1)
        self.t.sample({"RT"}, False, 3)
        self.assertEqual(self.t.remaining("ruin",3),28)

    def test_nicole(self):
        self.t.sample({"LB"},False,1)
        self.t.sample({"Y"},False,2)
        self.assertEqual(self.t.remaining("def",2),0)
        self.t.sample({"RB"},False,3)
        self.assertEqual(self.t.remaining("def",3),5.5)
        self.assertEqual(self.t.agent,0)

    def test_dash(self):
        self.t.select(2)
        for i, moving in enumerate((False,True)):
            self.t.sample({"A"},moving,i)
            self.t.sample({"X"},moving,i+.1)
            self.assertEqual(bool(self.t.remaining("def",i+.1)),moving)

    def test_reconnect(self):
        self.t.sample(None,False,1)
        self.t.sample({"LB"},False,2)
        self.assertEqual(self.t.agent,0)
