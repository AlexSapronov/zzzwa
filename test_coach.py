import unittest

import numpy as np

from coach import advise, bar_spec, collect, read_bar
from overlay import CFG
from tracker import Tracker
from vision import Icon, create


class CoachTest(unittest.TestCase):
    def setUp(self):
        self.model = Tracker(CFG)
        self.frame = np.zeros((80,240,3), np.uint8)
        self.frame[5:10,:63] = (220,170,50)
        self.spec = bar_spec(self.frame,(0,5,100,5),"p.e")

    def test_fill(self):
        self.assertEqual(read_bar(self.frame,self.spec),63)
        self.assertIsNone(read_bar(self.frame*0,self.spec))
        self.assertIsNone(read_bar(self.frame[2:],self.spec))
        self.assertIsNone(read_bar(np.roll(self.frame,30,axis=1),self.spec))

    def test_layout(self):
        flags,values,ok = collect(self.frame,{"n.e@r":self.spec,"n.e@p":self.spec,
            "r.r@n":self.spec},{"n.active":(True,)},self.model)
        self.assertTrue(ok)
        self.assertEqual(self.model.agent,2)
        self.assertEqual(values,{"r.r":63})

    def test_icon_overrides_button_prediction(self):
        self.frame[6:9,10:14] = 0
        spec = create(self.frame,(8,3,10,10),"r.active")
        spec.update(fixed_x=8,fast_off=True)
        icon = Icon(spec)
        for _ in range(2):
            flags,values,ok = collect(self.frame,{},{"r.active":icon.scan(self.frame)},self.model)
        self.assertEqual(self.model.agent,1)
        self.assertFalse(icon.scan(np.roll(self.frame,100,axis=1))[0])

    def test_discrete(self):
        _,data,_ = collect(self.frame,{},{"n.r=25":(True,)},self.model)
        self.assertEqual(data,{"n.r":25})
        _,data,_ = collect(self.frame,{},{"n.r=25":(True,), "n.r=75":(True,)},self.model)
        self.assertNotIn("n.r",data)

    def hint(self,flags,**values):
        return advise(self.model,set(flags.split()),values,1,{})

    def test_missing_and_conflict(self):
        for flags in ("", "stun normal", "sobek stun"):
            self.assertIn("не определена", self.hint(flags,left=10))
        self.assertNotIn("RT", self.hint("stun p.ult"))
        self.assertNotIn("RT", self.hint("sobek p.ult",left=8))

    def test_finisher(self):
        self.model.select(2)
        self.assertIn("RB → Пироис · RT → вправо",
            self.hint("stun n.ex",left=12,**{"p.db":50}))
        self.assertNotIn("RT", self.hint("stun",left=10,**{"p.db":49}))

    def test_double(self):
        self.assertIn("вверх",self.hint("stun def",left=91,**{"p.db":100}))
        self.assertNotIn("вверх",self.hint("stun def",left=91,**{"p.db":60}))

    def test_switch_and_refresh(self):
        self.assertIn("LB → Николь", self.hint("normal n.ex",daze=93))
        self.assertIn("RB → Рокси", self.hint("normal n.ex def",daze=93))
        self.assertIn("стик", self.hint("stun",left=58,**{"n.r":25}))
        self.model.mark("def",0)
        self.assertNotIn("стик",self.hint("stun",left=58,**{"n.r":25}))

    def test_energy(self):
        hint = advise(self.model,{"normal"},{"r.e":80,"r.r":100},1,{"ex_percent":{"r":70}})
        self.assertIn("вихрь",hint)
