"""Match icon interiors along a HUD row. No game or input dependencies."""
import base64

import cv2
import numpy as np


def create(frame, rect, name, threshold=.81):
    x, y, w, h = rect
    patch = frame[y:y+h, x:x+w].copy()
    if min(w, h) < 8 or max(w, h) > 160 or patch.shape[:2] != (h, w):
        raise ValueError("Выделите только значок, от 8 до 160 пикселей по каждой стороне.")
    if patch.astype(float).std(axis=(0, 1)).max() < 9:
        raise ValueError("Слишком мало деталей. Захватите контрастный рисунок.")
    data = cv2.imencode(".png", patch)[1]
    return dict(name=name, threshold=threshold, y=y, shape=list(frame.shape[:2]),
                png=base64.b64encode(data).decode("ascii"))


class Icon:
    def __init__(self, spec):
        self.spec = spec
        data = np.frombuffer(base64.b64decode(spec["png"]), np.uint8)
        self.patch = cv2.imdecode(data, cv2.IMREAD_COLOR)
        self.active = False
        self.count = 0

    def scan(self, frame):
        if list(frame.shape[:2]) != self.spec["shape"]:
            raise ValueError("Изменилось разрешение. Пересоздайте образцы.")
        h, w = self.patch.shape[:2]
        y = self.spec["y"]
        # Horizontal position changes when other buffs expire.
        pad = max(6, h // 2)
        top = max(0, y - pad)
        left, right = 0, frame.shape[1]
        if "fixed_x" in self.spec:
            left = max(0, self.spec["fixed_x"]-4)
            right = self.spec["fixed_x"]+w+4
        band = frame[top:y+h+pad, left:right]
        scores = cv2.matchTemplate(band, self.patch, cv2.TM_CCOEFF_NORMED)
        _, score, _, (x, dy) = cv2.minMaxLoc(scores)
        # Reject the same silhouette in a different colour.
        hit = band[dy:dy+h, x:x+w]
        error = float(cv2.absdiff(hit, self.patch).mean())
        present = score >= self.spec["threshold"] and error <= 52
        self.count = self.count + 1 if present != self.active else 0
        if self.count >= (1 if self.spec.get("fast_off") and not present else 2):
            self.active, self.count = present, 0
        return self.active, score, (x + left, top + dy)
