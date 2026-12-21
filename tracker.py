"""Pure logic. Predictions never count as screen detections."""
AGENTS = ("Пироис", "Рокси", "Николь")
LABELS = {"def": "Николь · защита", "ruin": "Пироис · Ruinveil",
          "upper": "Пироис · верхняя"}


class Tracker:
    def __init__(self, config):
        self.config = config
        self.previous = None
        self.reset()

    def reset(self):
        self.ends = {}
        self.select(0)

    def select(self, index):
        self.agent = index % 3
        self.dash_until = -1
        self.charging = False

    def mark(self, action, now, field=0):
        if action == "reset":
            self.reset()
        elif action in LABELS:
            self.ends[action] = now + self.config["seconds"][action] + field

    def remaining(self, key, now):
        return max(0, self.ends.get(key, now) - now)

    def sample(self, buttons, moving, now):
        old, self.previous = self.previous, buttons
        if buttons is None or old is None:
            self.select(self.agent)
            return
        pressed = buttons - old
        for key, action in self.config["buttons"].items():
            if key in pressed and action:
                self.mark(action, now)
                if action == "reset":
                    return
        if not self.config["auto"]:
            return
        if self.agent == 0 and "RT" in pressed:
            self.mark("ruin", now)
        if self.agent == 2:
            if "Y" in pressed:
                self.charging = True
            if self.charging and "Y" not in buttons:
                self.charging = False
                self.mark("def", now, self.config["field_estimate"]["Y"])
            if "RT" in pressed:
                self.mark("def", now, self.config["field_estimate"]["RT"])
            if "A" in pressed:
                self.dash_until = now + .4 if moving else -1
            if "X" in pressed and now <= self.dash_until:
                if self.remaining("def", now) < self.config["seconds"]["def"]:
                    self.mark("def", now)
                self.dash_until = -1
        if ("RB" in pressed) != ("LB" in pressed):
            self.select(self.agent + (1 if "RB" in pressed else -1))
