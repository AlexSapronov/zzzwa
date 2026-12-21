"""Windows desktop overlay, single primary monitor."""
import ctypes as c
import json
from pathlib import Path
import struct
import time
import tkinter as tk
from tkinter import messagebox, simpledialog

import cv2
import mss
import numpy as np
from PIL import Image, ImageTk

from tracker import AGENTS, LABELS, Tracker
from vision import Icon, create

BASE = Path(__file__).resolve().parent
DB = BASE / "icons.json"
CFG = json.loads((BASE / "profile.json").read_text(encoding="utf8"))
BG, LIGHT, MINT, GOLD = "#121621", "#e7edf7", "#53e9bf", "#ffcb70"
MASKS = {"UP":1, "DOWN":2, "LEFT":4, "RIGHT":8, "LB":256, "RB":512,
         "A":4096, "X":16384, "Y":32768}


def pad():
    state = c.create_string_buffer(16)
    for slot in range(4):
        if c.windll.xinput1_4.XInputGetState(slot, state) == 0:
            mask, _, rt, x, y = struct.unpack_from("<HBBhh", state.raw, 4)
            keys = {k for k, v in MASKS.items() if mask & v}
            if rt > 50:
                keys.add("RT")
            return keys, x*x + y*y > 8500**2
    return None, False


class HUD:
    def __init__(self, root, capture):
        self.root, self.capture = root, capture
        self.model = Tracker(CFG)
        self.specs = json.loads(DB.read_text(encoding="utf8")) if DB.exists() else {}
        self.icons = {k: Icon(v) for k, v in self.specs.items()}
        self.area = dict(left=0, top=0, width=root.winfo_screenwidth(),
                         height=int(root.winfo_screenheight()*CFG["capture_fraction"]))
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-alpha", .94)
        root.geometry(f'+{CFG["left"]}+{self.area["height"]+8}')
        self.canvas = tk.Canvas(root, bg=BG, width=370, height=200, highlightthickness=0)
        self.canvas.pack()
        root.update_idletasks()
        user = c.windll.user32
        user.GetParent.restype = c.c_void_p
        hwnd = c.c_void_p(user.GetParent(c.c_void_p(root.winfo_id())))
        style = user.GetWindowLongW(hwnd, -20)
        user.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x08000000)
        self.prev_keys = set()
        self.editing = False
        self.next_frame = 0
        self.status = {}
        self.error = ""
        self.tick()

    def grab(self):
        return cv2.cvtColor(np.asarray(self.capture.grab(self.area)), cv2.COLOR_BGRA2BGR)

    def calibrate(self):
        self.editing = True
        try:
            frame = self.grab()
            win = tk.Toplevel(self.root)
            win.overrideredirect(True)
            win.attributes("-topmost", True)
            win.geometry("+0+0")
            photo = ImageTk.PhotoImage(Image.fromarray(frame[:, :, ::-1]))
            view = tk.Canvas(win, width=photo.width(), height=photo.height()+36,
                             bg=BG, highlightthickness=0, cursor="crosshair")
            view.pack()
            view.create_image(0, 0, image=photo, anchor="nw")
            view.create_text(15, photo.height()+16, anchor="w", fill=LIGHT,
                             text="Выделите рисунок внутри значка   ·   Esc — отмена")
            start = []

            def down(e):
                start[:] = [e.x, e.y]

            def drag(e):
                if start:
                    view.delete("box")
                    view.create_rectangle(*start, e.x, e.y, outline=MINT, tags="box")

            def finish(e):
                if not start:
                    return
                x, y = start
                rect = min(x,e.x), min(y,e.y), abs(e.x-x), abs(e.y-y)
                start.clear()
                try:
                    spec = create(frame, rect, "", CFG["threshold"])
                except ValueError as exc:
                    messagebox.showwarning("ZZZWA", str(exc), parent=win)
                    return
                key = simpledialog.askstring("ZZZWA", "1 — Николь DEF    2 — Ruinveil    3 — верхняя"
                    "\nИли введите имя отдельного эффекта", parent=win)
                if key and key.strip():
                    key = {"1":"def","2":"ruin","3":"upper"}.get(key.strip(), key.strip())
                    spec["name"] = LABELS.get(key, key)
                    self.save(key, spec)
                win.destroy()

            view.bind("<Button-1>", down)
            view.bind("<B1-Motion>", drag)
            view.bind("<ButtonRelease-1>", finish)
            win.bind("<Escape>", lambda e: win.destroy())
            win.focus_force()
            self.root.wait_window(win)
        finally:
            self.editing = False
            self.model.previous = None

    def save(self, key, spec):
        if spec:
            self.specs[key] = spec
            self.icons[key] = Icon(spec)
        else:
            self.specs.pop(key, None)
            self.icons.pop(key, None)
        self.status.pop(key, None)
        tmp = DB.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.specs, ensure_ascii=False), encoding="utf8")
        tmp.replace(DB)

    def draw(self, now, connected):
        cv = self.canvas
        cv.delete("all")
        rows = list(dict.fromkeys([*LABELS, *self.icons]))
        cv.configure(height=75+len(rows)*40)

        def label(x, y, text, col=LIGHT, size=10):
            cv.create_text(x,y,anchor="w",fill=col,text=text,font=("Segoe UI",size,"bold"))

        label(12,17,"ZZZWA    /    " + ("Xbox" if connected else "нет Xbox"), MINT)
        label(220,17,"≈ " + AGENTS[self.model.agent], GOLD)
        for i, key in enumerate(rows):
            y = 52 + i*40
            label(12,y,LABELS.get(key,key)[:19])
            remaining = self.model.remaining(key, now)
            if remaining:
                label(170,y,f"≈{remaining:.1f} с",GOLD)
                fraction = min(1, remaining / CFG["seconds"][key])
                cv.create_rectangle(12,y+13,12+345*fraction,y+16,fill=GOLD,width=0)
            if key in self.status:
                active, score, _ = self.status[key]
                label(248,y,("ВИДЕН " if active else "нет ") + f"{score:.2f}",
                      MINT if active else "#a5b2c7",9)
            else:
                label(248,y,"нет кадра" if key in self.icons else "без образца","#a5b2c7",9)
        label(12,55+40*len(rows),self.error or "F8 образец   F9 сброс   F10 выход   F11 убрать",GOLD if self.error else LIGHT,9)

    def tick(self):
        now = time.monotonic()
        keys = {i for i in range(1,12) if c.windll.user32.GetAsyncKeyState(111+i) & 0x8000}
        pressed, self.prev_keys = keys-self.prev_keys, keys
        if 10 in pressed:
            self.root.destroy()
            return
        if 8 in pressed or 11 in pressed:
            try:
                if 8 in pressed:
                    self.calibrate()
                elif self.icons:
                    names = list(self.icons)
                    prompt = "\n".join(f"{i+1}. {LABELS.get(k,k)}" for i,k in enumerate(names))
                    index = simpledialog.askinteger("Удалить образец",prompt,parent=self.root,
                                                     minvalue=1,maxvalue=len(names))
                    if index:
                        self.save(names[index-1], None)
            except Exception as exc:
                messagebox.showerror("ZZZWA", str(exc), parent=self.root)
            self.model.previous = None
            self.root.after(50,self.tick)
            return
        for n in pressed:
            if n in (1,2,3,4,9):
                self.model.mark({1:"def",2:"ruin",3:"upper"}.get(n,"reset"),now)
            if 5 <= n <= 7:
                self.model.select(n-5)
        buttons, moving = pad()
        self.model.sample(buttons,moving,now)
        if now >= self.next_frame:
            self.next_frame = now + CFG["interval_ms"]/1000
            self.status, self.error = {}, ""
            if self.icons:
                try:
                    frame = self.grab()
                    for key, icon in self.icons.items():
                        self.status[key] = icon.scan(frame)
                except Exception as exc:
                    self.error = "F11 · " + str(exc)[:40]
            self.draw(now,buttons is not None)
        self.root.after(12,self.tick)


if __name__ == "__main__":
    c.windll.user32.SetProcessDPIAware()
    with mss.MSS() as capture:
        root = tk.Tk()
        HUD(root,capture)
        root.mainloop()
