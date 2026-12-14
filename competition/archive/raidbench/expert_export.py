"""Export training-only records and keep all development metrics in a separate report."""

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from .expert import FRESH, SEARCH, VALID, army, sources
from .expert_select import mean_score, previous, top
from .site.scripts.suite_policy import pack
from .transfer_report import paired


def stats(scores):
    return dict(
        n=len(scores),
        stars=mean(s for s, d in scores),
        destruction=mean(d for s, d in scores),
        triples=sum(s == 3 for s, d in scores),
        zero=sum(s == 0 for s, d in scores),
    )


def pool(out, k):
    return previous(out, k, "initial") + sum([previous(out, k, f"round-{j}") for j in (1, 2, 3)], [])


def selection(out, k):
    return json.loads((out / "select" / (k + ".json")).read_text())[1]


def report(out):
    info = {}
    for split in ["train", "dev"]:
        rows = sources(split)
        data = {}
        stages = defaultdict(list)
        checks = defaultdict(list)
        for x in rows:
            k = x["slug"]
            bank = pool(out, k)
            assert len(bank) == len({tuple(g) for g, y in bank}) == 256
            for n in (12, 64, 128, 192, 256):
                stages[str(n)].append(top(bank[:n], 1)[0][1])
            if split == "dev":
                stages["random256"].append(top(bank[:64] + previous(out, k, "random", 192), 1)[0][1])
            data[k] = selection(out, k)
            for name, r in data[k].items():
                checks[name].append(r["fresh"])
                if name == "expert":
                    checks["static"].append(r["static"])
        comparisons = {}
        for name, scores in checks.items():
            if name == "expert":
                continue
            comparisons[name] = paired(
                [mean_score(a)[0] - mean_score(b)[0] for a, b in zip(checks["expert"], scores, strict=True)]
            )
        experts = [v["expert"] for v in data.values()]
        info[split] = dict(
            search={n: stats(v) for n, v in stages.items()},
            fresh={n: stats(sum(v, [])) for n, v in checks.items()},
            paired_star_gain=comparisons,
            triples_per_layout=Counter(sum(s == 3 for s, d in r["fresh"]) for r in experts),
            armies=Counter(
                max(army(r["winner"])["army"], key=lambda k: army(r["winner"])["army"][k] * housing(k))
                for r in experts
            ),
            by_seed=[stats([r["fresh"][i] for r in experts]) for i in range(len(FRESH))],
        )
        if split == "dev":
            (out / "dev-results.json").write_text(pack(data))
    (out / "report.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps(info["dev"]["fresh"]))
    print(json.dumps(info["dev"]["paired_star_gain"]))


def housing(k):
    from .site.scripts.suite_policy import COST, TROOPS

    return COST[TROOPS.index(k)]


def export(out):
    from contextlib import ExitStack

    dest = out / "dataset"
    dest.mkdir(exist_ok=True)
    train = sources("train")
    assert not set(x["slug"] for x in train) & {x["slug"] for x in sources("dev")}
    counts = Counter()
    labels = Counter()
    decisions = defaultdict(list)
    with ExitStack() as stack:
        files = {}

        def emit(name, r):
            if name not in files:
                files[name] = stack.enter_context((dest / (name + ".jsonl")).open("w"))
            print(pack(r), file=files[name])
            counts[name] += 1

        for x in train:
            k = x["slug"]
            selected = selection(out, k)["expert"]
            saved, b = json.loads((out / "branch" / (k + ".json")).read_text())
            assert saved == selected and len(b["demos"]) == 2
            for d in b["demos"]:
                emit("openings-sft", d)
            emit(
                "plans",
                dict(
                    slug=k,
                    draft=selected["winner"][:15],
                    plan=selected["plan"],
                    target_mode=selected["winner"][28],
                    shortlist=selected["shortlist"],
                    source_seeds=[SEARCH, *VALID],
                ),
            )
            for i, (g, y) in enumerate(pool(out, k)):
                emit("search", dict(slug=k, seed=SEARCH, round=i // 64, genome=g, outcome=y))
            for c in b["cases"]:
                assert c["slug"] == k and c["seed"] in [8311, 8312]
                bs = c["branches"]
                assert len({tuple(v["tokens"][1:]) for v in bs}) == len(bs)
                best = bs[c["best"]]
                assert best["outcome"] == max(v["outcome"] for v in bs)
                assert all(v["future"][0]["t"] == c["tick"] + 1 for v in bs)
                emit("counterfactuals", c)
                counts["branches"] += len(bs)
                lift = best["outcome"][0] - bs[0]["outcome"][0]
                labels["better_stars"] += int(lift > 0)
                labels["improves"] += int(best["outcome"] > bs[0]["outcome"])
                labels["shifted"] += int(c["offset"] != 0)
                if c["unique"]:
                    key = pack(c["messages"])
                    decisions[key].append((best["tokens"], k))
        for key, records in decisions.items():
            tokens = records[0][0]
            if any(y != tokens for y, k in records):
                labels["ambiguous_inputs"] += 1
                continue
            labels["retarget" if tokens[0] else "keep"] += 1
            emit("spells-sft", dict(messages=json.loads(key) + [dict(role="assistant", content=pack(tokens))]))
    assert counts["openings-sft"] == 160 and counts["search"] == 20480
    meta = dict(
        counts=counts,
        labels=labels,
        sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(dest.glob("*.jsonl"))},
    )
    (dest / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(counts, labels)


if __name__ == "__main__":
    d = Path(sys.argv[1])
    report(d)
    if "--data" in sys.argv:
        export(d)
