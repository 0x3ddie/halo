"""Only CPU workers. Checkpoint each block locally and resume without rerunning completed trials."""

import json
import sys
from pathlib import Path

import modal

from .expert import initial, sources
from .site.scripts.suite_policy import pack
from .transfer_rollouts import image

app = modal.App("clashbench-cpu-expert")


@app.function(
    image=image, cpu=1, memory=1536, timeout=600, max_containers=96, retries=0, serialized=True, include_source=False
)
def worker(task):
    op, x, args = task
    if op == "shared":
        from competition.raidbench.robust_probes import shared

        return shared(x, args)
    if op == "probe":
        from competition.raidbench.robust_probes import probe

        return probe(x, args)
    if op == "race":
        from competition.raidbench.robust_cpu import worker_impl

        return worker_impl(x, args)
    if op == "search":
        from competition.raidbench.expert import score_batch

        return score_batch(x, args)
    if op == "select":
        from competition.raidbench.expert_select import select

        return select(x, args)
    if op == "branch":
        from competition.raidbench.expert_branch import branch

        return branch(x, args)
    raise ValueError(op)


def execute(out, phase, tasks):
    from .strategy_rules import RULESET

    out.mkdir(parents=True, exist_ok=True)
    stamp = out / "ruleset.txt"
    if stamp.exists():
        if stamp.read_text().strip() != RULESET:
            raise ValueError("different simulator version. Use a fresh output directory")
    elif any(out.glob("*/*.json")):
        raise ValueError("unversioned rollout cache. Use a fresh output directory")
    else:
        stamp.write_text(RULESET + "\n")
    folder = out / phase
    folder.mkdir(parents=True, exist_ok=True)
    pending = []
    for key, task in tasks:
        f = folder / (key + ".json")
        if not f.exists():
            pending.append((key, task))
        else:
            assert json.loads(f.read_text())[0] == json.loads(pack(task[2])), "stale search block"
    print(phase, len(pending), "pending", flush=True)

    if pending:
        for i, result in enumerate(worker.map([t for key, t in pending], order_outputs=True, return_exceptions=True)):
            key, task = pending[i]
            if isinstance(result, Exception):
                print("ERROR", key, str(result)[:400], flush=True)
                continue
            f = folder / (key + ".json")
            tmp = f.with_suffix(".part")
            tmp.write_text(pack([task[2], result]))
            tmp.replace(f)
            if i % 20 == 0:
                print(phase, i + 1, len(pending), flush=True)
    assert all((folder / (k + ".json")).exists() for k, t in tasks)


def blocks(x, gs):
    return [(x["slug"] + "-" + str(j), ("search", x, gs[j : j + 32])) for j in range(0, len(gs), 32)]


if __name__ == "__main__":
    out = Path(sys.argv[1])
    train, dev = sources("train"), sources("dev")
    assert not {x["slug"] for x in train} & {x["slug"] for x in dev}
    with modal.enable_output(), app.run():
        if sys.argv[2] == "initial":
            execute(out, "initial", [task for x in train + dev for task in blocks(x, initial(x))])
            execute(out, "random", [task for x in dev for task in blocks(x, initial(x, 256)[64:])])
        else:
            from .expert_select import drive

            drive(out, train, dev, sys.argv[2], execute, blocks)
