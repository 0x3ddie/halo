"""Optional single-turn, greedy comparison on the same 12 choices."""

import json, os, sys
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler
from concurrent.futures import ThreadPoolExecutor
from .menu_data import question


def main(out, key):
    src = json.loads((out / "eval-maps.json").read_text())
    target = out / "remote.jsonl"
    seen = (
        {(r["model"], r["slug"]) for r in map(json.loads, target.read_text().splitlines())}
        if target.exists()
        else set()
    )

    def one(job):
        m, x = job
        body = dict(model=m, messages=question(x), temperature=0, max_tokens=128, reasoning={"effort": "none"})
        req = Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        )
        try:
            with build_opener(ProxyHandler({})).open(req, timeout=50) as res:
                data = json.load(res)
            text = data["choices"][0]["message"]["content"].strip()
            return dict(
                model=m,
                slug=x["slug"],
                choice=int(text) if text in map(str, range(12)) else None,
                cost=data["usage"].get("cost"),
            )
        except Exception as e:
            print(m, x["slug"], type(e).__name__, getattr(e, "code", None), flush=True)

    with ThreadPoolExecutor(4) as pool, target.open("a") as f:
        for r in pool.map(
            one,
            [
                (m, x)
                for m in ["anthropic/claude-sonnet-5.5", "google/gemini-3.8-flash"]
                for x in src
                if (m, x["slug"]) not in seen
            ],
        ):
            if r:
                print(json.dumps(r), file=f, flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), os.environ["OPENROUTER_API_KEY"])
