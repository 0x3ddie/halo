"""Generate the measured leaderboards and downloadable entry kit from saved public development data."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

HERE = Path(__file__).resolve().parent
DIST = HERE.parent / "dist"
DL = DIST / "downloads"
BOARDS = set(range(900000, 900012))


def parse_csv(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def build(outputs):
    pilot = outputs / "raidbench-calibration-v1"
    dev = outputs / "inkling-draft-dev-eval"
    kit = pilot / "model-kit/entry"
    result = {}
    for view, filename, policy, field, labels in [
        ("draft", dev/"results.csv", "arm", "map_seed", ["tuned","fixed_air","base"]),
        ("entry", pilot/"entry-probe/results.csv", "side", "map_seed", ["N","E","S","W"]),
        ("army", pilot/"results.csv", "army", "development_map_seed", ["fixed_air","electro_air","riders","witch_titan"]),
    ]:
        records = parse_csv(filename)
        assert {int(r[field]) for r in records} == BOARDS
        assert all(r[field] == r["battle_seed"] for r in records)
        assert {r[policy] for r in records} == set(labels)
        assert len(records) == (84 if view=="draft" else 48)
        omit = {"watch"}
        fields = [k for k in records[0] if k not in omit]
        with (DL/f"{view}.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(records)
        result[view] = {}
        for label in labels:
            rows = [r for r in records if r[policy]==label]
            board_scores = []
            for b in sorted(BOARDS):
                entries = [r for r in rows if int(r[field])==b]
                if view=="draft" and label!="fixed_air":
                    assert len(entries)==3 and {r["decoding_seed"] for r in entries}=={"17","29","53"}
                else:
                    assert len(entries)==1
                board_scores.append([
                    mean(int(r["stars"]) for r in entries),
                    mean(float(r["destruction_pct"]) for r in entries),
                    sum(r.get("valid","True")=="True" for r in entries),
                ])
            result[view][label] = {
                "stars": mean(x[0] for x in board_scores), "damage": mean(x[1] for x in board_scores),
                "valid": sum(x[2] for x in board_scores), "total":len(rows),
                "boards":board_scores,
            }
    audit=json.loads((dev/"independent-audit.json").read_text())
    assert audit["verified"] and audit["arms"]["tuned"]["same_army_as_script"]==36
    for key, scores in result["draft"].items():
        verified=audit["arms"][key]
        assert all(scores[k]==verified[v] for k,v in (("stars","stars"),("damage","destruction_pct"),("valid","valid"),("total","total")))
    for view, location, name in (("army",pilot,"arm_means"),("entry",pilot/"entry-probe","means")):
        expected=json.loads((location/"summary.json").read_text())[name]
        for key, scores in result[view].items():
            assert expected[key]==[scores["stars"],scores["damage"]]
    (DIST/"data/results.js").write_text("window.CLASH_RESULTS="+json.dumps(result,separators=(",",":"))+";\n")
    files = {f:(kit/f).read_bytes() for f in ("prompts.jsonl","blank-submission.jsonl")}
    files["score.py"] = (kit/"score.py").read_text().replace("root.parent.parent/'entry-probe/results.csv'","root/'entry.csv'").encode()
    files["compare.py"] = (HERE/"metrics_compare.py").read_bytes()
    files["README.txt"] = (HERE/"metrics_readme.txt").read_bytes()
    files["entry.csv"] = (DL/"entry.csv").read_bytes()
    files["always-south.jsonl"] = files["blank-submission.jsonl"].replace(b'null',b'"S"')
    with ZipFile(DL/"clashbench-entry.zip","w") as z:
        for filename, payload in files.items():
            z.writestr(ZipInfo(filename),payload,compress_type=ZIP_DEFLATED)
    print("Generated",sum(len(group) for group in result.values()),"rows across three views and a seven-file kit")


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("outputs",type=Path,help="Directory containing the two original development runs")
    build(cli.parse_args().outputs)
