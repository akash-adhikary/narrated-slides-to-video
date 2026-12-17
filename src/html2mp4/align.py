"""Find where each sentence and word falls in a long reading, by lining it up with the same text read by the voice on this computer.

An online voice that reads several slides in one go gives one recording and no timings. The local voice (Kokoro) reads the same
sentences with known word times; the two recordings are matched sound by sound (dynamic time warping over normalised mel cepstra), so
a moment in one can be looked up in the other. Nothing leaves the computer."""
import numpy as np

HOP = 0.04                                  # seconds per step of the match
BREAK = 0.5                                 # silence put between the sentences of the local reading


def _features(audio, sr):
    """Mel cepstra every HOP seconds, normalised so that two different speakers are comparable, plus loudness."""
    from scipy.fft import dct
    hop, win = int(HOP * sr), int(0.05 * sr)
    n = max(1, 1 + (len(audio) - 1) // hop)
    x = np.pad(np.asarray(audio, np.float32), (win // 2, win + hop))
    frames = np.lib.stride_tricks.sliding_window_view(x, win)[::hop][:n] * np.hanning(win)
    spec = np.abs(np.fft.rfft(frames, 2048)) ** 2
    f = np.fft.rfftfreq(2048, 1 / sr)
    mel = lambda h: 2595 * np.log10(1 + h / 700)
    edges = 700 * (10 ** (np.linspace(mel(80), mel(7600), 28) / 2595) - 1)
    bank = np.stack([np.clip(np.minimum((f - a) / (b - a), (c - f) / (c - b)), 0, None) for a, b, c in zip(edges, edges[1:], edges[2:])])
    e = spec @ bank.T
    loud = np.log(e.sum(1) + 1e-8)
    top = np.percentile(loud, 95)
    voiced = loud > top - 6.5
    c = dct(np.log(e + np.exp(top - 12)), axis=1, norm="ortho")[:, 1:13]
    ref = c[voiced] if voiced.sum() > 5 else c
    c = (c - ref.mean(0)) / (ref.std(0) + 1e-6)
    c[~voiced] = 0.0
    level = np.clip((loud - top) / 6.5, -1.0, 0.0)[:, None] * 5.0        # speech against silence matters most
    return np.hstack([c, level])


def _path(a, b):
    """The cheapest way through both recordings, as (index in a, index in b) pairs."""
    n, m = len(a), len(b)
    d = np.sqrt(np.maximum(0, (a ** 2).sum(1)[:, None] + (b ** 2).sum(1)[None] - 2 * a @ b.T)).astype(np.float32)
    total = np.full((n + 1, m + 1), np.inf, np.float32); total[0, 0] = 0
    move = np.zeros((n + 1, m + 1), np.int8)
    for s in range(2, n + m + 1):                                        # one anti-diagonal at a time
        i = np.arange(max(1, s - m), min(n, s - 1) + 1); j = s - i
        c = d[i - 1, j - 1]
        opts = np.stack([total[i - 1, j - 1] + 2 * c, total[i - 1, j] + c, total[i, j - 1] + c])
        k = opts.argmin(0); total[i, j] = opts[k, np.arange(len(i))]; move[i, j] = k
    i, j, out = n, m, []
    while i > 0 and j > 0:
        out.append((i - 1, j - 1)); k = move[i, j]
        i, j = (i - 1, j - 1) if k == 0 else (i - 1, j) if k == 1 else (i, j - 1)
    out.reverse()
    return np.array(out), d


def _quiet(audio, sr):
    """Quiet stretches of 60 ms or more, as (start, end) seconds."""
    hop = int(0.01 * sr); k = len(audio) // hop
    if k < 3: return []
    rms = np.sqrt((np.asarray(audio[:k * hop], np.float32).reshape(k, hop) ** 2).mean(1))
    q = np.concatenate([[False], rms <= max(0.004, 0.08 * float(np.percentile(rms, 95))), [False]]).astype(np.int8)
    up, down = np.where(np.diff(q) == 1)[0], np.where(np.diff(q) == -1)[0]
    return [(i * 0.01, j * 0.01) for i, j in zip(up, down) if j - i >= 6]


REACH, OPTIONS = 2.5, 7                      # how far from the first match a break may be (s), and how many to weigh
SHORTEST = 0.25                             # a quieter moment shorter than this can be inside a word: never a sure break
PAUSE, SURE = 70.0, 12.0                    # what a second of pause is worth, and how much worse every other place for a break must be


def align(audio, refs, sr=24000):
    """`refs`: [(the local reading of a sentence, [(word, seconds), ...])], in order. Returns, for each sentence, a dict: `start` and
    `end` in seconds in `audio`, `words` with their times from `start`, and `ok` (False when that stretch doesn't sound like it).

    A first match of everything says roughly where each break is. Then every pair of nearby pauses is tried as a sentence's two ends
    and compared with the sentence itself, and the best set of breaks overall is kept. (Taking the longest pause near each break is
    wrong when someone says "So…" and waits: the pause after "So" is longer than the one before it.)"""
    audio = np.asarray(audio, np.float32); total = len(audio) / sr; n = len(refs)
    gap = np.zeros(int(BREAK * sr), np.float32)
    starts = np.cumsum([0] + [len(r) + len(gap) for r, _ in refs])[:-1] / sr
    fa = _features(audio, sr); whole = _features(np.concatenate([x for r, _ in refs for x in (r, gap)][:-1]), sr)
    path, _ = _path(whole, fa)
    first = np.zeros(path[-1, 0] + 1, int); first[path[::-1, 0]] = path[::-1, 1]
    at = lambda t: float(first[min(len(first) - 1, max(0, int(round(t / HOP))))]) * HOP
    quiet = _quiet(audio, sr)
    inner = [g for g in quiet if g[0] > 0.02 and g[1] < total - 0.02]
    a0 = next((g[1] for g in quiet if g[0] <= 0.02), 0.0); a1 = next((g[0] for g in quiet if g[1] >= total - 0.02), total)
    near = [[(a0, a0)]]
    for s in range(1, n):
        want = at(starts[s] - BREAK / 2)
        c = sorted((g for g in inner if g[0] - REACH <= want <= g[1] + REACH), key=lambda g: max(0.0, g[0] - want, want - g[1]) - 0.5 * min(g[1] - g[0], 1.0))
        near.append(sorted(c[:OPTIONS]) or [(want, want)])
    near.append([(a1, a1)])
    feats = [whole[int(round(starts[s] / HOP)): max(int(round(starts[s] / HOP)) + 2, int(round((starts[s] + len(refs[s][0]) / sr) / HOP)))] for s in range(n)]
    best = {0: {0: (0.0, None)}}; kept = {}; edge = {}
    for s in range(n):
        best[s + 1] = {}
        for i, g0 in enumerate(near[s]):
            if i not in best[s]: continue
            for j, g1 in enumerate(near[s + 1]):
                x, y = int(round(g0[1] / HOP)), int(round(g1[0] / HOP)); size = y - x
                if size < 2 or not min(0.35 * len(feats[s]), len(feats[s]) - 18, 12) <= size <= 2.8 * len(feats[s]) + 12: continue
                p, d = _path(feats[s], fa[x:y])
                step = np.diff(p, axis=0, prepend=p[:1] - 1).sum(1)
                c = float((d[p[:, 0], p[:, 1]] * step).sum())
                kept[s, i, j] = (p, c / (len(feats[s]) + size), g0, g1)
                edge[s, i, j] = c - PAUSE * min(g1[1] - g1[0], 1.0); c = best[s][i][0] + edge[s, i, j]
                if j not in best[s + 1] or c < best[s + 1][j][0]: best[s + 1][j] = (c, i)
        if not best[s + 1]: return [{"start": 0.0, "end": 0.0, "words": [], "ok": False, "cost": 9.9} for _ in refs]
    rest = {n: {0: 0.0}}                                              # the cheapest way from each break to the end
    for s in range(n - 1, -1, -1):
        rest[s] = {}
        for (q, i, j), c in edge.items():
            if q == s and j in rest[s + 1]: rest[s][i] = min(rest[s].get(i, np.inf), c + rest[s + 1][j])
    j, picks, sure = 0, [], [True] * (n + 1)
    for s in range(n - 1, -1, -1):
        i = best[s + 1][j][1]; picks.append(kept[s, i, j]); j = i
        if s: sure[s] = all(best[s][o][0] + rest[s][o] - best[n][0][0] > SURE for o in best[s] if o != i and o in rest[s]) and near[s][i][1] - near[s][i][0] >= SHORTEST
    picks.reverse()
    pace = [(g1[0] - g0[1]) / max(0.2, len(r) / sr) for (_, _, g0, g1), (r, _) in zip(picks, refs)]
    mid, usual = float(np.median(pace)), float(np.median([c for _, c, _, _ in picks]))
    out = []
    for q, ((p, c, g0, g1), k, (r, words)) in enumerate(zip(picks, pace, refs)):
        steady = 0.55 * mid < k < 1.8 * mid or abs(k - mid) * len(r) / sr < 0.7   # ("Ready?" can be drawn out: a short one is judged in seconds)
        start = (g0[0] + g0[1]) / 2 if q else max(0.0, g0[1] - 0.2)          # in the middle of the pause: no soft start or fading end is lost
        end = (g1[0] + g1[1]) / 2 if q < n - 1 else total
        when = np.zeros(p[-1, 0] + 1, int); when[p[::-1, 0]] = p[::-1, 1]
        times, prev = [], 0.0
        for w, t in words:
            prev = min(max(prev, g0[1] - start + when[min(len(when) - 1, int(round(t / HOP)))] * HOP), max(0.0, end - start - 0.05)); times.append((w, round(prev, 3)))
        out.append({"start": start, "end": end, "words": times, "ok": bool(sure[q] and sure[q + 1] and steady and c < 1.45 * usual), "cost": c})
    return out
