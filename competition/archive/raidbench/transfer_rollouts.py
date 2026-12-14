"""Score independent, deterministic rollout tasks on CPU only."""

from pathlib import Path
import json, sys
import modal

root = Path(__file__).parent
app = modal.App("clashbench-rollout-tables")
image = modal.Image.debian_slim(python_version="3.12")
for p in [
    *root.glob("*.py"),
    root / "site/scripts/suite_policy.py",
    *root.glob("data/*combat.json"),
    root / "data/cc_troop_ids.json",
    root / "data/ability_sources.json",
    root / "data/combat_levels.json.gz",
]:
    if not p.name.startswith("test_"):
        image = image.add_local_file(p, "/root/competition/raidbench/" + str(p.relative_to(root)))


@app.function(
    image=image, cpu=1, memory=1024, timeout=360, max_containers=32, retries=0, serialized=True, include_source=False
)
def table(x, seed):
    from competition.raidbench.transfer_data import score

    data = score(x, seed)
    return dict(
        slug=x["slug"],
        seed=seed,
        scores=data["scores"],
        plans=[json.loads(r["messages"][-1]["content"]) for r in data["labels"][1:]],
    )


if __name__ == "__main__":
    out = Path(sys.argv[1])
    tasks = [
        (x, seed)
        for split, seeds in [("train", [712, 713]), ("dev", [17, 29, 53]), ("eval", [17, 29, 53])]
        for x in json.loads((out / (split + "-maps.json")).read_text())
        for seed in seeds
    ]
    file = out / "tables.jsonl"
    seen = {(r["slug"], r["seed"]) for r in map(json.loads, file.read_text().splitlines())} if file.exists() else set()
    tasks = [t for t in tasks if (t[0]["slug"], t[1]) not in seen]
    with modal.enable_output(), app.run(), file.open("a") as f:
        for i, r in enumerate(table.starmap(tasks, order_outputs=False)):
            print(json.dumps(r), file=f, flush=True)
            if i % 20 == 0:
                print(i, flush=True)
