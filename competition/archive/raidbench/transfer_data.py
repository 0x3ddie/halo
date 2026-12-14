"""Freeze creator-separated maps before scoring. Compute rollout labels only on train."""

import json, sys, hashlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from .published_meta import published, PACK
from .army_sft import play, DRAFTS, scouting, StrategicRaid, decode, prompt, pack


def variants(x):
    w = [(b["x"], b["y"]) for b in x["buildings"] if b["defId"] == "wall"]
    for i in (1, -1):
        for j in (1, -1):
            for points in ([(a * i, b * j) for a, b in w], [(b * j, a * i) for a, b in w]):
                dx, dy = map(min, zip(*points))
                yield {(a - dx, b - dy) for a, b in points}


def freeze(out):
    src = json.loads(PACK.read_text())
    old = len(src)
    src.extend(json.loads(p.read_text()) for p in sorted((out / "pages").glob("*.json")))
    groups = list(range(len(src)))
    walls = [list(variants(x)) for x in src]
    authors = [x["source"]["authorHandle"] for x in src]
    for i in range(len(src)):
        for j in range(i):
            if (authors[i] and authors[i] == authors[j]) or any(len(walls[i][0] & w) >= 280 for w in walls[j]):
                a, b = sorted([groups[i], groups[j]])
                groups = [a if g == b else g for g in groups]
    chosen = {}
    for i in range(old, len(src)):
        if authors[i] and groups[i] >= old:
            chosen.setdefault(groups[i], src[i])
    rows = sorted(chosen.values(), key=lambda x: hashlib.sha256(x["slug"].encode()).digest())
    assert len(rows) >= 60
    for k, part in [("eval", rows[:16]), ("dev", rows[16:28]), ("train", rows[28:])]:
        print(k, len(part))
        (out / (k + "-maps.json")).write_text(pack(part))
    (out / "split.json").write_text(
        json.dumps(
            [
                dict(slug=x["slug"], author=authors[i], component=g, digest=x["source"]["placementDigestSha256"])
                for i, (x, g) in enumerate(zip(src, groups))
            ],
            indent=2,
        )
    )


def score(x, seed=711):
    layout = published(x)
    view = dict(phase="army", state=scouting(layout, seed))
    armies = [decode(view, p) for p in DRAFTS]
    trials = [[play(layout, seed, a, s) for s in range(4)] for a in armies]

    def label(v, p):
        decode(v, p)
        return dict(messages=prompt(v) + [dict(role="assistant", content=pack(p))])

    best = max(range(3), key=lambda i: max(t[0] for t in trials[i]))
    labels = [label(view, DRAFTS[best])]
    for a, t in zip(armies, trials):
        v = dict(phase="plan", state=StrategicRaid(layout, a, seed).observe())
        labels.append(label(v, max(t, key=lambda r: r[0])[1]))
    return dict(slug=x["slug"], scores=[[r[0] for r in t] for t in trials], labels=labels)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    if sys.argv[2] == "freeze":
        freeze(out)
    else:
        rows = json.loads((out / "train-maps.json").read_text())
        with ProcessPoolExecutor(8) as pool, (out / "teachers.jsonl").open("w") as f:
            for i, x in enumerate(pool.map(score, rows)):
                print(pack(x), file=f, flush=True)
                if i % 8 == 0:
                    print(i, flush=True)
