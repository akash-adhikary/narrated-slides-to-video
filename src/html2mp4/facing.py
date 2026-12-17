"""A character facing the other way: its pictures and clips mirrored, with the mark of the emblem on its chest turned back so it still reads correctly.

A character drawn looking left has its back to the content when it stands on the left. ensure() makes the turned version once and keeps it in the
library (hidden, with the character); facing() gives the one that looks into the slide from the side it stands on.
"""
import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage


def mark(im):
    """Where the blue mark of the emblem is: (left, top, right, bottom), or None when it can't be seen (the character is turned away, or it's covered)."""
    a = np.asarray(im.convert("RGBA")).astype(np.float32); r, g, b, al = (a[..., i] for i in range(4)); h, w = r.shape; hi, lo = a[..., :3].max(2), a[..., :3].min(2)
    blue = (al > 200) & (b > r + 40) & (b > g + 16) & (b > 100); pale = (al > 200) & (hi - lo < 40) & (hi > 140) & (b > r - 26)
    lab, n = ndimage.label(ndimage.binary_dilation(blue, iterations=max(3, w // 70)))
    best = None
    for k in range(1, n + 1):
        m = blue & (lab == k); size = int(m.sum())
        if size < w * h * 0.0012: continue
        ys, xs = np.nonzero(m); box = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1); bw, bh = box[2] - box[0], box[3] - box[1]
        paper = pale[box[1]:box[3], box[0]:box[2]].mean()                       # a mark on a light disc: there is paper between its parts
        if paper > 0.22 and 0.5 < bw / bh < 1.8 and (best is None or size > best[0]): best = (size, box)
    return best and best[1]


def disc(im, box):
    """The light disc the mark is on, as an ellipse (cx, cy, 2x2 shape), and how well an ellipse fits what is seen there (0 to 1)."""
    a = np.asarray(im.convert("RGBA")).astype(np.float32); r, g, b, al = (a[..., i] for i in range(4)); h, w = r.shape; hi, lo = a[..., :3].max(2), a[..., :3].min(2)
    cx, cy, R = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, max(box[2] - box[0], box[3] - box[1]) * .85; yy, xx = np.mgrid[:h, :w]
    m = ((al > 200) & (((hi - lo < 30) & (hi > 150)) | ((b > r + 30) & (b > g + 12)))) & ((xx - cx) ** 2 + (yy - cy) ** 2 < R * R)
    m = ndimage.binary_opening(ndimage.binary_closing(m, iterations=3), iterations=6); lab, n = ndimage.label(m)
    if not n: return None
    k = int(np.argmax(ndimage.sum(m, lab, range(1, n + 1)))) + 1; m = ndimage.binary_fill_holes(lab == k); ys, xs = np.nonzero(m); C = np.cov(np.vstack([xs, ys])); v, e = np.linalg.eigh(C)
    if v[0] <= 1: return None
    S = e @ np.diag(2 * np.sqrt(v)) @ e.T; c = (xs.mean(), ys.mean()); P = np.linalg.inv(S) @ np.vstack([(xx - c[0]).ravel(), (yy - c[1]).ravel()]); el = ((P ** 2).sum(0) <= 1).reshape(h, w)
    return (c[0], c[1], S), float((m & el).sum() / max(1, (m | el).sum()))


def discs(frames, boxes):
    """The disc of every frame. It keeps its place and shape beside the mark, so the frames where it is seen best say where it is in the others."""
    seen = []
    for f, b in zip(frames, boxes):
        d = b and disc(f, b)
        if d: bw, bh = b[2] - b[0], b[3] - b[1]; seen.append((d[1], (d[0][0] - b[0]) / bw, (d[0][1] - b[1]) / bh, d[0][2] / bh))
    if not seen: return [None] * len(frames)
    best = sorted(seen, key=lambda x: -x[0])[:max(3, len(seen) // 3)]; ox, oy = (float(np.median([x[i] for x in best])) for i in (1, 2)); S = np.median([x[3] for x in best], axis=0)
    return [b and (b[0] + ox * (b[2] - b[0]), b[1] + oy * (b[3] - b[1]), S * (b[3] - b[1])) for b in boxes]


def turned(im, box=None, on=None):
    """The picture mirrored. `box`: where its mark is in the original, `on`: the disc it is on. Only the mark is turned back; the disc, its rim and its light stay mirrored."""
    src = im.convert("RGBA"); a = np.asarray(src).astype(np.float32); out = np.asarray(ImageOps.mirror(src)).astype(np.float32).copy()
    if not box or not on: return Image.fromarray(out.astype(np.uint8), "RGBA")
    h, w = a.shape[:2]; cx, cy, S = on; yy, xx = np.mgrid[:h, :w]; inv = np.linalg.inv(S); q = inv @ np.vstack([(xx - cx).ravel(), (yy - cy).ravel()]); inside = np.sqrt((q ** 2).sum(0)).reshape(h, w)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]; core = (b > r + 45) & (b > g + 22) & (inside < .97)
    if core.sum() < 30: return Image.fromarray(out.astype(np.uint8), "RGBA")
    ink_c = np.median(a[core][:, :3], 0); bluish = (b - r > 14) & (b - g > 3) & (inside < .95); wide = ndimage.binary_dilation(bluish, iterations=2) & (inside < .97); clean = (inside < .92) & ~wide & (a[..., :3].max(2) > 130)
    wgt = ndimage.gaussian_filter(clean.astype(np.float32), 10) + 1e-4; paper = np.stack([ndimage.gaussian_filter(a[..., c] * clean, 10) / wgt for c in range(3)], -1)
    d = paper - ink_c; ink = np.clip(((paper - a[..., :3]) * d).sum(-1) / np.maximum(1, (d * d).sum(-1)), 0, 1) * wide                # how much of each pixel is ink, so edges stay smooth
    ink = np.clip((ink - .1) / .8, 0, 1)
    flip = lambda x: x[:, ::-1]; wipe = np.clip(flip(ndimage.gaussian_filter(wide.astype(np.float32), .7)), 0, 1)[..., None]; paper_m = flip(paper)
    out[..., :3] = out[..., :3] * (1 - wipe) + paper_m * wipe
    F = np.diag([-1., 1.]) @ S @ np.diag([-1., 1.]); P = S @ np.linalg.inv(F) @ np.vstack([(xx - (w - 1 - cx)).ravel(), (yy - cy).ravel()])                          # the mirrored disc, point for point on the original
    at = [(P[1] + cy).reshape(h, w), (P[0] + cx).reshape(h, w)]; k = ndimage.map_coordinates(ink, at, order=1)[..., None]; col = np.stack([ndimage.map_coordinates(np.where(ink > .9, a[..., c], ink_c[c]), at, order=1, mode="nearest") for c in range(3)], -1)
    out[..., :3] = out[..., :3] * (1 - k) + col * k
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def face_other_way(frames):
    """Every frame of a picture or a clip, mirrored, its emblem still the right way round."""
    boxes = [mark(f) for f in frames]; on = discs(frames, boxes)
    return [turned(f, b, o) for f, b, o in zip(frames, boxes, on)]


# ---------------------------------------------------------------- in the library

def looks(item): return item.get("looks") if (item or {}).get("looks") in ("left", "right") else ""


def made(item):
    """The turned version of a character, if there is one and it was made from the pictures it has now."""
    from html2mp4 import media
    t = (item or {}).get("turned") or {}; v = media.get(t.get("id") or "")
    return v if v and t.get("from") == _source(item) and media.path(v).exists() else None


def _source(item): return [item["bytes"], sorted((item.get("actions") or {}).items())]


def facing(item, side):
    """The character as it should stand on `side` of the slide: looking towards the middle. The character itself when it already does, when nobody said which
    way it looks, or when its turned version hasn't been made yet."""
    if not item or not looks(item) or looks(item) != side: return item
    v = made(item)
    return {**v, "speaker": item.get("speaker"), "voice": item.get("voice")} if v else item


def needed(module):
    """The character a module needs turned and doesn't have yet, or None."""
    from html2mp4 import media, script
    lead = script.presenter_of(module)
    for who, side in ((lead[0], lead[1]) if lead else (None, None), (getattr(module, "companion", ""), "left")):
        it = media.actor(who) if who else None
        if it and looks(it) == side and not made(it): return it
    return None


def ensure(item, status=None):
    """Make the turned version of a character (a minute or two, once): its sheet of pictures, and every clip it acts with."""
    from html2mp4 import media
    if made(item): return made(item)
    say = status or (lambda t: None); an = item["animated"]; say(f"Turning {item['name']} to face the slide (once)")
    old = media.get((item.get("turned") or {}).get("id") or "")
    if old: media.delete(old["id"])
    rows = [face_other_way(media.frames(item, r)) for r in range(an.get("rows", 1))]; data, w, h = media._sprite_rows(rows)
    v = media._store(data, "webp", w, h, True, f"{item['name']} (facing the other way)", item["kind"], item.get("description", ""), item["id"], "turned", dict(an), {"action_of": item["id"]})
    acts = {}
    for k, (name, cid) in enumerate((item.get("actions") or {}).items(), 1):
        c = media.get(cid)
        if not c: continue
        say(f"Turning {item['name']} to face the slide: {name} ({k} of {len(item['actions'])})")
        data, w, h = media._encode_webm(face_other_way(media.video_frames(c)), c.get("fps", 24), True)
        acts[name] = media._store(data, "webm", w, h, True, f"{item['name']} {name} (facing the other way)", c["kind"], "", c["id"], "turned", None, {"seconds": c["seconds"], "fps": c.get("fps", 24), "poster": c.get("poster", 0), "action_of": v["id"]})["id"]
    with media._lock:
        items = media.listing(); next(i for i in items if i["id"] == v["id"])["actions"] = acts; main = next(i for i in items if i["id"] == item["id"]); main["turned"] = {"id": v["id"], "from": _source(main)}; media._save(items)
    return media.get(v["id"])
