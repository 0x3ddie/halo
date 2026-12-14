"""Render a static comparison from verified dev results, including seed and board splits."""

from pathlib import Path
import json
import csv
from statistics import mean

site = Path(__file__).resolve().parents[1] / "dist"
data = json.loads((site / "downloads/inkling-suite.json").read_text())
with (site / "downloads/suite-sides.csv").open() as f:
    sides = list(csv.DictReader(f))
assert {(int(r["board"]), r["side"]) for r in sides} == {
    (b, s) for b in range(1, 13) for s in "NESW"
} and len(sides) == 48
uniform = mean(float(r["stars"]) for r in sides)
damage = mean(float(r["destruction_pct"]) for r in sides)
names = {
    "army": "Army composition",
    "scout": "Base analysis",
    "plan": "Strategy planning",
    "adapt": "Adaptation",
    "full": "Full raid",
}
tips = {
    "army": "The same controller deploys both drafts. Inkling chooses two camp troop types, the first count, a donation, siege, spell packs and four hero–pet pairs. The interface fills remaining camp and donation capacity where possible.",
    "scout": "A fixed army attacks from the chosen side. Only the side affects raid outcomes. Town Hall coordinates and defense counts are scored separately.",
    "plan": "Both agents use the same army. Inkling chooses two entry points, a split and order for seven groups, a spell interval and nine targets. The schedule runs without intervention.",
    "adapt": "Both agents see the same east-side opening and choose where to cast one Freeze spell at second seven. The controller finishes the raid.",
    "full": "Inkling drafts, plans and sees the live state before each scheduled spell. It can keep the target or replace it. The interface follows the schedule between casts. The script starts with its fixed army and retargets spells using its own controller.",
}


def cell(a):
    return f"<td><strong>{a['stars']:.2f} ★</strong><span>{a['destruction_pct']:.2f}%</span></td>"


def compare(label, a, b):
    return f'<tr><th scope="row">{label}</th>{cell(a)}{cell(b)}<td><strong>{a["stars"] - b["stars"]:+.2f} ★</strong><span>{a["destruction_pct"] - b["destruction_pct"]:+.2f} pp</span></td></tr>'


def table(label, rows):
    return f'<div class="stats-scroll" tabindex="0" role="region" aria-label="{label}"><table class="paired summary"><thead><tr><th scope="col">{label}</th><th scope="col">Inkling</th><th scope="col">Script</th><th scope="col">Gap</th></tr></thead><tbody>{rows}</tbody></table></div>'


def breakdown(t, d):
    a = d["inkling"]
    pairs = d["paired_stars"]
    board = table(
        "Base",
        "".join(compare(b, v["inkling"], v["script"]) for b, v in d["boards"].items()),
    )
    seed = table(
        "Seed", "".join(compare(s, v, d["script"]) for s, v in d["seeds"].items())
    )
    return f'<details id="{t}"><summary>{names[t]}</summary><p>{tips[t]}</p><p>Inkling submitted {a["valid"]} valid episodes and earned three stars {a["triples"]} times in 60 trials. On the same base, it earned more stars than the script {pairs["higher"]} times, tied {pairs["equal"]} times and earned fewer {pairs["lower"]} times.</p>{seed}{board}</details>'


template = (
    (site / "entry239.html")
    .read_text()
    .split("<h1")[0]
    .replace("Entry-side SFT", "Base Inkling vs scripts")
    .replace(
        "Compare base Inkling and checkpoint 239 with correct and shuffled scouts.",
        "See how base Inkling performed on five tasks across 12 simulated villages.",
    )
)
template = template.replace(
    "</style>",
    """.report .summary{width:100%}.report .summary th:first-child{width:34%}
.report .summary td span{white-space:nowrap}
@media(max-width:660px){.report .stats-scroll .summary :is(th,td){font-size:clamp(11px,3vw,15px);padding:12px 3px}.report .summary th:first-child{width:30%}.report .summary :is(th,td):last-child{width:26%}}
</style>""",
)
a = data["full"]["inkling"]
b = data["full"]["script"]
sc = data["scout"]["inkling"]
traces = [
    json.loads(line)
    for line in (site / "downloads/inkling-episodes.jsonl").read_text().splitlines()
]
changes = sum(
    action["type"] == "cast"
    and (action["x"], action["y"]) != (planned["x"], planned["y"])
    for r in traces
    if r["task"] == "full"
    for action, planned in zip(r["actions"], r["inputs"][1]["actions"])
    if planned["type"] == "cast"
)
valid = sum(d["inkling"]["valid"] for d in data.values())
lead = f"On full raids, base Inkling averaged {a['stars']:.2f} stars and {a['destruction_pct']:.2f}% destruction. The script averaged {b['stars']:.2f} stars and {b['destruction_pct']:.2f}%."
page = (
    template
    + f"""<h1 class="cb-display">Base Inkling vs scripts</h1>
<p class="cb-lead">{lead}</p>
<nav class="method-nav"><a class="cb-btn cb-btn--small" href="downloads/inkling-suite.csv" download>Download 300 scores</a><a class="stats-link" href="downloads/inkling-episodes.jsonl" download>Model decisions and actions</a><a class="stats-link" href="downloads/inkling-suite.json" download>Summary JSON</a></nav></div>
<section class="cb-band board-band"><div class="cb-container"><h2 class="cb-h2">Five tasks on the same 12 bases</h2>
<p>Each cell shows mean stars and destruction. The gap subtracts the script from Inkling. Destruction gaps use percentage points (pp). Compare agents within each row.</p>
{table("Task", "".join(compare(names[t], d["inkling"], d["script"]) for t, d in data.items()))}
<p>Inkling located the Town Hall in <strong>{sc["hall"]} of 60</strong> trials and counted air defenses correctly at <strong>{sc["coverage"]} of 240</strong> probes. The script got all 12 locations and 48 counts right. Only entry direction affects the base analysis raid score.</p>
<p>Choosing uniformly among the four sides averages <strong>{uniform:.2f} stars</strong> and {damage:.2f}% destruction. Inkling matched that star average even though it beat the script’s least-covered entry rule. <a class="stats-link" href="downloads/suite-sides.csv" download>Check all 48 entries</a></p>
<p>During full raids, Inkling issued {a["overrides"]} retarget commands across {a["casts"]} spell decisions. Only {changes} changed the planned coordinates. It earned three stars in {a["triples"]} of 60 raids. The script earned three stars in {b["triples"]} of 12.</p><p>Replaying Inkling’s 60 drafts and plans without live changes yielded 0.70 stars and 39.78% destruction. Retargeting gained a star in three raids, lost one in two and left 55 unchanged. <a class="stats-link" href="downloads/suite-follow.csv" download>Compare both replays</a></p></div></section>
<section class="cb-container board-breakdown"><h2 class="cb-h2">Results by seed and base</h2><p>Each seed covers 12 bases. Each base score averages five model trials against one deterministic reference run.</p>
{"".join(breakdown(t, d) for t, d in data.items())}</section>
<section class="cb-band method-band"><div class="cb-container method-split"><h2 class="cb-h2">What Inkling controlled</h2><div class="method-article">
<p>Base Inkling-2-Mini used no adapter. It sampled numeric choices at temperature 1 from the allowed values for each field. The interface supplied the JSON structure, deployment template and capacity arithmetic. {valid} of 300 episodes were valid. This measures play with those constraints. It does not test free-form JSON generation or independent rule recall.</p>
<p>Seeds 17, 29, 53, 71 and 97 vary model decisions. Each layout keeps its simulator seed. We replayed the decisions locally and checked completed raids action by action. Invalid episodes earn zero. Each base has equal weight.</p>
<p>The 12 development villages come from one layout family. These trials measure sampling variation on familiar layouts. All 40 held-out bases remain unused.</p>
<a class="stats-link" href="agents.html#scores">Inspect the scripted baselines</a><br><a class="stats-link" href="downloads/suite-episodes.jsonl" download>Download scripted actions</a></div></div></section></main><footer data-footer></footer></body></html>"""
)
(site / "suite.html").write_text(page + "\n")


def update(file, start, end, content):
    p = site / file
    html = p.read_text()
    i = html.index(start)
    j = html.index(end, i + len(start))
    p.write_text(html[:i] + content + html[j:])


update(
    "results.html",
    '<p class="cb-lead">',
    '<h2 class="cb-h2" style="margin-top:44px">',
    f"""<p class="cb-lead">{lead} Compare all five tasks across 300 model trials and 60 scripted runs.</p>
<nav class="method-nav"><a class="cb-btn" href="suite.html">Five-task results</a><a class="stats-link" href="downloads/inkling-suite.csv" download>Download paired scores</a></nav>
""",
)
update(
    "index.html",
    '<section class="finding-band"',
    "</section>",
    f"""<section class="finding-band" aria-labelledby="find-title"><div class="cb-container finding-grid"><div><h2 id="find-title">Can Inkling run a full raid?</h2><p>{lead}</p><a href="suite.html">Compare all five tasks</a></div><div class="mini-results"><h3>Mean stars per full raid</h3><div class="result-line"><span>Base Inkling</span><strong>{a["stars"]:.2f}</strong></div><div class="strip"><i style="--value:{a["stars"] / 3 * 100:.3f}%"></i></div><div class="result-line"><span>Scripted agent</span><strong>{b["stars"]:.2f}</strong></div><div class="strip silver"><i style="--value:{b["stars"] / 3 * 100:.3f}%"></i></div><small>12 development bases, five model seeds per base. <a href="entry239.html">See the earlier entry experiment</a></small></div></div>""",
)
