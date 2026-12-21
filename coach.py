"""Visual measurements and deterministic advice for Pyrois / Roxy / Nicole."""
import numpy as np

TEAM = ("p", "r", "n")
NAMES = ("Пироис", "Рокси", "Николь")
BARS = {"daze", "left", "hp"} | {a+"."+m for a in TEAM for m in ("e","r","db")}
FLAGS = {"normal","stun","sobek"} | {a+"."+m for a in TEAM for m in ("active","ex","ult")}


def is_bar(key):
    return key.split("@")[0] in BARS and "=" not in key


def bar_spec(frame, rect, key):
    """Sample left end of a partially or fully filled bar."""
    x,y,w,h = rect
    if w < 16 or h < 2 or h > 90 or min(x,y)<0 or y+h>len(frame) or x+w>frame.shape[1]:
        raise ValueError("Выделите горизонтальную шкалу внутри рамки.")
    if "@" in key and key.split("@",1)[1] not in TEAM:
        raise ValueError("Варианты расположения: @p, @r, @n.")
    sample = frame[y:y+h, x:x+max(2,w//12)]
    color = np.median(sample, axis=(0,1))
    if color.max() < 65:
        raise ValueError("Левый край должен быть заполнен ярким цветом.")
    return dict(name=key, kind="bar", rect=list(rect), color=color.tolist(),
                shape=list(frame.shape[:2]))


def read_bar(frame, spec):
    if list(frame.shape[:2]) != spec["shape"]:
        return None
    x,y,w,h = spec["rect"]
    delta = np.abs(frame[y:y+h,x:x+w].astype(np.int16)-spec["color"])
    mask = (delta.max(axis=2) <= spec.get("tolerance",45)).mean(axis=0) >= .4
    indices = np.flatnonzero(mask)
    # No matching colour might mean a hidden gauge. Never infer zero.
    if len(indices)<2 or indices[0] > max(2,w*.06):
        return None
    end = int(indices[-1])+1
    if len(indices)/end < .76:
        return None
    return round(100*end/w)


def collect(frame, specs, status, model):
    flags = {key for key, result in status.items() if result[0]}
    active = [i for i,a in enumerate(TEAM) if a+".active" in flags]
    if len(active)==1 and model.agent != active[0]:
        model.select(active[0])
    layout = TEAM[model.agent]
    values = {}
    for key, spec in specs.items():
        name, _, variant = key.partition("@")
        if variant and variant != layout:
            continue
        if spec.get("kind") == "bar":
            if not variant and name+"@"+layout in specs:
                continue
            if len(active)>1 and variant:
                continue
            value = read_bar(frame,spec)
            if value is not None:
                values[name] = value
    # Optionally train individual stack counts as exact icon templates.
    discrete = {}
    for key in flags:
        name, _, raw = key.partition("=")
        if name in BARS and raw.isdigit() and 0 <= int(raw) <= 100:
            discrete.setdefault(name,set()).add(int(raw))
    for name, options in discrete.items():
        if len(options)==1:
            values[name] = options.pop()
        else:
            values.pop(name,None)
    return flags, values, len(active)==1


def phase(flags):
    hits = flags & {"normal","stun","sobek"}
    if len(hits)!=1:
        return "?"
    return hits.pop()


def advise(model, flags, values, now, config):
    state = phase(flags)
    def action(agent, text):
        switch = ("", "RB → ", "LB → ")[(agent-model.agent)%3]
        return switch + NAMES[agent] + " · " + text

    def ready(agent):
        limit = config.get("ex_percent",{}).get(agent)
        return agent+".ex" in flags or (limit is not None and values.get(agent+".e",-1)>=limit)

    if state=="?":
        return "Цель не определена · F8"
    if sum(a+".active" in flags for a in TEAM)>1:
        return "Смена агента · ждём кадр"
    power = values.get("p.r",0) >= config.get("basic_percent",50)
    basic = "X · усиленная" if power else ("Y" if ready("p") else "X")
    db = values.get("p.db")
    ult = "p.ult" in flags or (db is not None and db>=50)
    if state=="sobek":
        return action(0,basic+" / парирование")
    field = "def" in flags
    predicted = model.remaining("def",now)
    # A missing icon alone cannot prove expiry. Keep both signals visible.
    refresh = not field and predicted < .6
    nicole = "RT" if "n.ult" in flags else ("Y" if ready("n") else None)
    if state=="stun":
        left = values.get("left")
        if left is not None and left<=18 and ult:
            return action(0,"RT → вправо · финиш")
        if refresh and nicole:
            return action(2,nicole+" · срез защиты")
        if left is None:
            return action(0,basic+" · следи за станом")
        if left>=55 and db is not None and db>=100 and "upper" not in flags and not model.remaining("upper",now):
            return action(0,"RT → вверх · две ульты")
        if refresh and values.get("n.r",0)>0 and left>35:
            return action(2,"стик + A → X")
        return action(0,basic+" · копи к финишу")
    if values.get("daze",0)>=88 and refresh and ready("n"):
        return action(2,"Y · перед станом")
    if db is not None and db<50 and (ready("p") or power):
        return action(0,basic+" · набор дБ")
    if "r.ult" in flags:
        return action(1,"RT · оглушение")
    if ready("r"):
        return action(1,"Y · вихрь" if values.get("r.r",0)>=99 else "Y · оглушение")
    return action(1,"X · оглушение")
