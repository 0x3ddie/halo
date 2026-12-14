"""Offline dashboard for the three Inkling raids, including partially completed runs."""

import argparse
import json
from html import escape
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit


def read(directory, path, default):
    file = directory / path
    return json.loads(file.read_text()) if file.is_file() else default


def label(key):
    return key.replace("_", " ").title()


def army(stock):
    return ", ".join(f"{n} {label(k)}" for k, n in stock.items()) or "None"


def link(url, text, **attrs):
    url = str(url)
    parts = urlsplit(url)
    if parts.scheme or parts.netloc or url.startswith("/") or "\\" in url or ".." in PurePosixPath(parts.path).parts:
        raise ValueError("Run dashboard links must point inside the run folder")
    extra = "".join(f' {k}="{escape(v, quote=True)}"' for k, v in attrs.items())
    return f'<a href="{escape(url, quote=True)}"{extra}>{escape(text)}</a>'


def score(result):
    if result is None:
        return '<span class="muted">Pending</span>'
    n = result["stars"]
    return (
        f'<span class="stars">{n} {"star" if n == 1 else "stars"}</span> '
        f'<span class="pct">{result["destruction_pct"]:.1f}%</span>'
    )


def links(directory, entries):
    return (
        '<div class="links">'
        + "".join(link(path, title) for path, title in entries if (directory / path).is_file())
        + "</div>"
    )


CSS = """
:root{color-scheme:light dark;--paper:#fafbf8;--ink:#17261c;--muted:#4b5d51;--rule:#bdc9bd;--link:#146033}
@media(prefers-color-scheme:dark){:root{--paper:#18211c;--ink:#f0f4ed;--muted:#bccdc0;--rule:#506456;--link:#9edda9}}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.54 system-ui,sans-serif}
main{max-width:62rem;margin:0 auto;padding:clamp(1.5rem,5vw,4rem) clamp(1rem,4vw,2.5rem)}
h1,h2,p{margin:0}h1{font-size:clamp(2rem,5vw,3.2rem);line-height:1.08;letter-spacing:-.045em}
h2{font-size:1.35rem;line-height:1.3;margin:2rem 0 .6rem}.lead{font-size:1.24rem;margin:.75rem 0 .4rem}
.context,.note,.pct,.muted{color:var(--muted)}p{max-width:70ch}.note{margin:.85rem 0;font-size:.95rem}
a{color:var(--link);text-decoration-thickness:1px;text-underline-offset:.19em}a:hover{text-decoration-thickness:2px}
a:focus-visible,summary:focus-visible{outline:3px solid var(--link);outline-offset:3px}
table{width:100%;margin-top:1.5rem;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:.9rem .7rem .9rem 0;text-align:left;border-bottom:1px solid var(--rule);vertical-align:top}
thead th{font-size:.9rem}tbody th{width:29%}.mobile-label{display:none}.stars,.pct{white-space:nowrap}
.stars{font-weight:650}.pct{display:block;font-size:.95rem}
.script-name{display:block;font-size:.84rem}.row-group{border-bottom:1px solid var(--rule)}
details{border-bottom:1px solid var(--rule)}summary{cursor:pointer;padding:.85rem 0;font-weight:650}
.housing{display:inline-block;margin-inline-start:.8rem;color:var(--muted);font-weight:400;font-size:.91rem}
.scout{margin:.55rem 0 1rem;max-width:68ch}.scout em{font-style:normal;font-weight:650}
dl{display:grid;grid-template-columns:minmax(8.5rem,10rem) 1fr;gap:.3rem .75rem;margin:.5rem 0 .8rem}
dt{color:var(--muted)}dd{margin:0}.links{display:flex;flex-wrap:wrap;gap:.35rem 1.2rem;align-items:baseline;margin:.4rem 0}
.links a{display:inline-block;padding:.18rem 0}details .links{margin:.7rem 0 1.1rem}
.cost{font-size:.9rem;color:var(--muted);margin-top:1.25rem}.visually-hidden{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden;white-space:nowrap}
@media(max-width:40rem){table,tbody{display:block}thead{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
tbody tr{display:block;border-bottom:1px solid var(--rule);padding:.7rem 0 1rem}tbody th,tbody td{border:0;width:auto;padding:0}
tbody th{display:block;margin:.15rem 0 .45rem}tbody td{display:grid;grid-template-columns:minmax(7.5rem,1fr) minmax(7.2rem,auto);align-items:baseline;gap:.2rem .75rem;padding:.18rem 0}
.mobile-label{display:block;color:var(--muted);font-size:.91rem}.pct{display:inline;margin-inline-start:.55rem}
dl{display:block}dt{margin:.55rem 0 .1rem}dd{margin:0}summary .housing{display:block;margin:0;margin-inline-start:1.1rem}
table{margin-top:.95rem}.script-name{font-size:.82rem}}
"""


def render(directory, comparison):
    directory = Path(directory)
    baselines = {row["target"]: row for row in read(directory, "baselines/summary.json", [])}
    control = read(directory, "same-army-control.json", {}).get("results", {})
    checks = {row["target"]: row for row in read(directory, "verification.json", [])}
    selection = read(directory, "selection.json", {})
    rows = comparison["results"]
    picked = {row["target"] for row in comparison["selected"]}
    names = {
        k: "Central CC & Longshot" if family == "central_cc_longshot" else label(family)
        for k, (family, _) in selection.get("blind_pool", {}).items()
    }
    wins = 0
    matched = 0
    table = []
    details = []
    for r in rows:
        k = r["target"]
        name = r["name"]
        pack = r["loadout"]
        best = r.get("script_result")
        fixed = control.get(k, {})
        if fixed and (fixed["family"], fixed["seed"], fixed["loadout"]) != (r["family"], r["seed"], pack):
            raise ValueError(f"Same-army control does not match {name}")
        if best:
            best_rank = (best["stars"], best["destroyed"])
            wins += (r["result"]["stars"], r["result"]["destroyed"]) > best_rank
            matched += 1
        replay = link(r["replay"], name, **{"aria-label": f"Watch Inkling attack {name}"})
        fixed_score = score(fixed.get("result"))
        scripted = score(best)
        if best and k in baselines:
            script_name = "Witch/Yeti" if r["script"] == "witch_yeti" else label(r["script"])
            href = f"baselines/{baselines[k]['replay']}"
            scripted += (
                '<span class="script-name">'
                + link(href, script_name, **{"aria-label": f"Watch the {script_name} script attack {name}"})
                + "</span>"
            )
        cells = "".join(
            f'<td role="cell"><span class="mobile-label" aria-hidden="true">{t}</span><span>{v}</span></td>'
            for t, v in [("Inkling", score(r["result"])), ("Best script", scripted), ("Same-army script", fixed_score)]
        )
        table.append(f'<tr role="row"><th scope="row" role="rowheader">{replay}</th>{cells}</tr>')
        v = checks.get(k, {})
        housing = f'<span class="housing">{v["camp_housing"]}/352 camp spaces</span>' if "camp_housing" in v else ""
        heroes = ", ".join(label(a) + (f" with {label(b)}" if b else "") for a, b in pack["heroes"].items())
        facts = [("Camp troops", army(pack["army"]))]
        if pack["squads"]:
            facts.append(("Squads", army(pack["squads"])))
        facts.extend(
            [
                ("Reinforcements", army(pack["cc_troops"])),
                ("Siege machine", label(pack["siege"]) if pack["siege"] else "None"),
                ("Home spells", army(pack["spells"])),
                ("Donated spells", army(pack["cc_spells"])),
                ("Heroes and pets", heroes or "None"),
            ]
        )
        if "spells_cast" in v:
            facts.append(("Spells cast", army(v["spells_cast"])))
        items = "".join(f"<dt>{escape(a)}</dt><dd>{escape(b)}</dd>" for a, b in facts)
        drill = links(
            directory,
            [
                (f"{k}/metrics.json", "Raid metrics"),
                (f"{k}/replay.json", "Replay frames"),
                (f"api-{k}.jsonl", "Model responses"),
                (f"baselines/{k}/scores.json", "Script scores"),
            ],
        )
        details.append(
            f'<details><summary>{escape(name)} {housing}</summary><p class="scout"><em>Inkling’s scout</em> <q>{escape(r["reason"])}</q></p><dl>{items}</dl>{drill}</details>'
        )
    if matched and matched == len(picked):
        lead = f"Inkling beat the best script on {wins} of {matched} bases."
    else:
        lead = f"{len(rows)} of {len(picked)} raids complete."
    missed = [v for k, v in names.items() if k not in picked]
    context = f"Base Inkling chose {len(picked)} of {len(names)} anonymous simulated TH19 layouts." if names else ""
    if len(missed) == 1 and missed[0] == "Central CC & Longshot":
        context = "Inkling scouted four anonymous layouts. It picked the three generated bases and passed on Central CC &amp; Longshot."
    foot = links(
        directory,
        [
            ("comparison.json", "Army drafts and scores"),
            ("verification.json", "Verified actions"),
            ("same-army-control.json", "Same-army controls"),
            ("baselines/summary.json", "Scripted results"),
            ("selection.json", "Target choices"),
        ],
    )
    extra = links(
        directory,
        [("api-selection.jsonl", "Selection response")]
        + [
            (f"baselines/{baselines[k]['replay']}", f"{v} scripted replay")
            for k, v in names.items()
            if k not in picked and k in baselines
        ]
        + [(f"baselines/{k}/scores.json", f"{v} script scores") for k, v in names.items() if k not in picked],
    )
    heads = "".join(
        f'<th scope="col" role="columnheader">{x}</th>'
        for x in ["Base replay", "Inkling", "Best script", "Same-army script"]
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Inkling’s TH19 raids</title><style>{CSS}</style></head>
<body><main><h1>Inkling’s TH19 raids</h1><p class="lead">{lead}</p><p class="context">{context}</p>
<table role="table"><caption class="visually-hidden">Stars and destruction on each selected base</caption>
<thead role="rowgroup"><tr role="row">{heads}</tr></thead><tbody role="rowgroup">{"".join(table)}</tbody></table>
<p class="note">Stars rank first, then destruction. The best script is the highest-scoring of three preset armies on the same layout. The same-army script uses Inkling’s full draft, enters from the west and can cast four spell types.</p>
<h2>Army drafts</h2>{"".join(details)}
<h2>Run data</h2>{foot}{extra}<p class="cost">Selection and raids cost ${comparison["total_cost_usd"]:.4f} on OpenRouter.</p>
</main></body></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Run directory containing comparison.json and replay artifacts")
    args = parser.parse_args()
    comparison = json.loads((args.directory / "comparison.json").read_text())
    (args.directory / "index.html").write_text(render(args.directory, comparison))


if __name__ == "__main__":
    main()
