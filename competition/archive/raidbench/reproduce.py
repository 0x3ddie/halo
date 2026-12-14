"""Verify local or HF-hosted data, then run the saved Halo recipe or score one model."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(__file__).with_name("transfer")


def verify(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected data digest for {path.name}")


def prepare(files, repo):
    checksums = json.loads((DATA / "checksums.json").read_text())
    for name in files:
        path = DATA / name
        if not path.exists():
            if not repo:
                raise ValueError(f"Supply the dataset with --dataset or put {name} in {DATA}")
            from huggingface_hub import hf_hub_download

            cached = Path(hf_hub_download(repo, name, repo_type="dataset"))
            verify(cached, checksums[name])
            path.write_bytes(cached.read_bytes())
        verify(path, checksums[name])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job", choices=["train", "eval", "check"])
    p.add_argument("--dataset", default=os.getenv("CLASHBENCH_DATASET"))
    p.add_argument("--model", default="thinkingmachines/Inkling-2-Mini")
    p.add_argument("--seed", nargs="+", type=int, default=[17, 29, 53])
    p.add_argument("--out", type=Path, default=Path("clashbench-raid-results.json"))
    args = p.parse_args()
    if args.job == "check":
        prepare(json.loads((DATA / "checksums.json").read_text()), args.dataset)
        print("Verified all six dataset files.")
        return
    if args.job == "train":
        prepare(["train-142.jsonl"], args.dataset)
        cmd = ["scripts/training/sft.py", "competition/raidbench/transfer/train-142.yaml"]
    else:
        prepare(["eval-maps.json"], args.dataset)
        cmd = [
            "-m",
            "competition.raidbench.judge",
            "--model",
            args.model,
            "--out",
            str(args.out.resolve()),
            "--seed",
            *map(str, args.seed),
        ]
    subprocess.run([sys.executable, *cmd], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
