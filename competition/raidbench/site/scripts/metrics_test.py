"""Check packaged CLI behavior without contacting an inference service."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import subprocess
import sys
import json

HERE = Path(__file__).resolve().parent
DIST = HERE.parent/"dist"
with TemporaryDirectory() as temp:
    dst=Path(temp)
    with ZipFile(DIST/"downloads"/"clashbench-entry.zip") as archive:
        assert archive.testzip() is None
        archive.extractall(dst)
    def run(*args, okay=True):
        p = subprocess.run([sys.executable,*args], cwd=dst, capture_output=True, text=True)
        assert (p.returncode==0)==okay, (args,p.stderr)
        return json.loads(p.stdout) if p.stdout and okay else None
    def lines(name):return [json.loads(line) for line in (dst/name).read_text().splitlines()]
    def write(name,rows):(dst/name).write_text("".join(json.dumps(row)+"\n" for row in rows))
    assert run("score.py","blank-submission.jsonl")["missing"]==12
    south=run("score.py","always-south.jsonl")
    assert (south["mean_stars"],round(south["mean_destruction_pct"],2),south["valid"])==(2,73.35,12)
    for side,stars,pct in (("N",1.58,67.67),("S",2,73.35),("E",1.92,76.83),("W",1.5,71.98)):
        rows=lines("blank-submission.jsonl")
        write("test.jsonl",[dict(r,response=side) for r in rows])
        obj=run("score.py","test.jsonl")
        assert (round(obj["mean_stars"],2),round(obj["mean_destruction_pct"],2))==(stars,pct)
    rows=lines("always-south.jsonl")
    rows[0]["response"]="e"
    rows[1]["response"]="N or W"
    rows[2]["response"]=None
    write("bad.jsonl",rows+[rows[3]])
    bad=run("score.py","bad.jsonl")
    assert (bad["valid"], bad["invalid"], bad["missing"])==(8,3,1)
    run("compare.py","shuffle","shuffled-prompts.jsonl")
    run("compare.py","shuffle","shuffled-prompts.jsonl",okay=False)
    true,shuf=lines("prompts.jsonl"),lines("shuffled-prompts.jsonl")
    assert len(true)==len(shuf)==12
    for a,b in zip(true,shuf):
        assert a["case_id"]==b["case_id"] and a["messages"]!=b["messages"]
        assert set(a)==set(b)=={"case_id","messages"}
        assert set(json.loads(a["messages"][1]["content"]))=={"coordinates","scout","army","entry_tiles"}
    assert sorted(json.dumps(r["messages"]) for r in true)==sorted(json.dumps(r["messages"]) for r in shuf)
    compare=run("compare.py","compare","always-south.jsonl","always-south.jsonl")
    assert compare["true_minus_shuffled"]=={"stars":0,"destruction_points":0}
    print("Passed CLI checks, all four constant scores, missing/invalid/repeated responses and shuffled-scout control")
