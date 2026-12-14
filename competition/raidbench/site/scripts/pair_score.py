"""Score the chosen entry and frozen original entry on exactly the same edited layout."""
import json
import sys
from pathlib import Path
from statistics import mean
from competition.raidbench.paired_bases import variants, classify
from suite_policy import SEEDS, SIDES, legal

ROOT = Path(__file__).resolve().parents[1] / "dist"
DOWN = ROOT / "downloads"


def summary(rows):
    def avg(key):
        return round(mean(r[key] for r in rows), 5)
    return dict(n=len(rows), switches=sum(r["old"] != r["new"] for r in rows),
                better=sum(r["gain"] > 0 for r in rows), worse=sum(r["gain"] < 0 for r in rows),
                stars=avg("stars"), frozen=avg("frozen"), gain=avg("gain"),
                destruction=avg("pct"), frozen_pct=avg("frozen_pct"),
                paired_gain=avg("paired_gain"), hall=sum(r["hall"] for r in rows),
                optimal_both=sum(r["optimal_both"] for r in rows))


def compare(raw, data, fresh):
    assert tuple(data["seeds"]) == SEEDS
    choices = {}
    for r in raw:
        key = (r["board"], r["edit"], r["seed"])
        p, = r["choices"]
        assert key not in choices and len(p) == 7
        assert all(type(x) is int and x in legal("scout", p[:j]) for j, x in enumerate(p))
        choices[key] = p
    assert len(choices) == 300
    pairs = []
    for i, b in enumerate(data["boards"], 1):
        for k, layout, edit in variants(i):
            if k == "original":
                continue
            assert b[k]["edit"] == edit
            runs = b[k]["runs"]
            label = classify(b["original"]["runs"], runs)
            assert b[k]["label"] == label
            town = next(x for x in layout["buildings"] if x["kind"] == "town_hall")
            check = next((c for c in fresh["cases"] if c["board"] == i and c["kind"] == k and c["repeated"]), None)
            def totals(rows):
                return {d: sum(row[d][0] for row in rows) for d in SIDES}
            before, after = totals(b["original"]["runs"]), totals(runs)
            for j, seed in enumerate(SEEDS):
                p = choices[i, k, seed]
                old, new = SIDES[choices[i, "original", seed][-1]], SIDES[p[-1]]
                def pct(side):
                    return round(mean(row[side][1] for row in runs), 5)
                pairs.append(dict(board=i, edit=k, seed=seed, old=old, new=new, label=label,
                    hall=p[:2] == [town["x"], town["y"]], stars=after[new]/5, frozen=after[old]/5,
                    gain=(after[new]-after[old])/5, pct=pct(new), frozen_pct=pct(old),
                    paired_gain=runs[j][new][0]-runs[j][old][0],
                    optimal_both=before[old]==max(before.values()) and after[new]==max(after.values()),
                    fresh_gain=None if not check else mean(row[new][0]-row[old][0] for row in check["runs"][k])))
    assert len(pairs) == 240
    repeated = [r for r in pairs if r["fresh_gain"] is not None]
    assert len(repeated)==25
    return dict(all=summary(pairs), confirmed=summary(repeated),
                fresh_gain=mean(r["fresh_gain"] for r in repeated),
                by_edit={k:summary([r for r in pairs if r["edit"]==k]) for k in data["boards"][0] if k!="original"},
                pairs=pairs, raw=raw)


if __name__ == "__main__":
    read = lambda path: json.loads(path.read_text())
    out = {}
    for name in ("base","sft"):
        result = compare(read(Path(sys.argv[1]) / (name+".json")), read(DOWN/"pairs.json"), read(DOWN/"confirm.json"))
        out[name] = result
        print(name, result["all"], result["confirmed"], result["fresh_gain"])
        print([(k,v["switches"],v["gain"]) for k,v in result["by_edit"].items()])
    (DOWN/"paired-models.json").write_text(json.dumps(out,indent=2)+"\n")
    (ROOT/"data/paired-models.js").write_text("window.pairedModels="+json.dumps({k:v["pairs"] for k,v in out.items()},separators=(",",":"))+";\n")
