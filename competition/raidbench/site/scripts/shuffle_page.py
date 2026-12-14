"""Build the paired report from verified traces. Keep the earlier benchmark pages intact."""

import json
from pathlib import Path

site = Path(__file__).resolve().parents[1] / "dist"


def data(key):
    return json.loads((site / "downloads" / key).read_text())


paired = data("shuffle142-paired.json")
base = data("inkling-suite.json")
trained = data("army142-suite.json")
wrong = data("shuffle142-suite.json")
names = dict(
    army="Army", scout="Scouting", plan="Planning", adapt="Adaptation", full="Full raid"
)


def cell(stars, damage, signed=False):
    return (
        f"<td><strong>{stars:+.2f} ★</strong><span>{damage:+.2f} pp</span></td>"
        if signed
        else f"<td><strong>{stars:.2f} ★</strong><span>{damage:.2f}%</span></td>"
    )


def shiftrow(label, x):
    s = x["correct_stars"] - x["shuffled_stars"]
    d = x["correct_pct"] - x["shuffled_pct"]
    if abs(d) < 0.005:
        d = 0.0
    return (
        f'<tr><th scope="row">{label}</th>'
        + cell(x["correct_stars"], x["correct_pct"])
        + cell(x["shuffled_stars"], x["shuffled_pct"])
        + cell(s, d, True)
        + "</tr>"
    )


def table(head, rows):
    return (
        '<div class="stats-scroll"><table><thead><tr>'
        + "".join(f'<th scope="col">{x}</th>' for x in head)
        + "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
    )


def original(t):
    return (
        '<tr><th scope="row">'
        + names[t]
        + "</th>"
        + "".join(
            cell(d["stars"], d["destruction_pct"])
            for d in [base[t]["inkling"], trained[t]["inkling"], trained[t]["script"]]
        )
        + "</tr>"
    )


def panel(k):
    return f'<article><h3 id="{k}-label"></h3><svg viewBox="0 0 440 440" id="{k}-map" role="img"></svg><strong id="{k}-score"></strong><div class="game-roster" id="{k}-army"></div><p id="{k}-choice"></p><details id="{k}-more"><summary>View model decisions</summary><pre id="{k}-raw"></pre></details></article>'


def total(t):
    return paired[t]["overall"]


f = total("full")
a = total("army")
sc = total("scout")
p = total("plan")
ad = total("adapt")
hall = wrong["scout"]["inkling"]["hall"]
damage = (
    f"Both averaged {f['correct_pct']:.2f}% destruction."
    if round(f["correct_pct"], 2) == round(f["shuffled_pct"], 2)
    else f"Destruction averaged {f['correct_pct']:.2f}% and {f['shuffled_pct']:.2f}%, respectively."
)
lead = f"Checkpoint 142 averaged {f['correct_stars']:.2f} stars with the correct map and {f['shuffled_stars']:.2f} with another village’s map. {damage}"
page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Map controls for checkpoint 142 | ClashBench</title>
<link rel="icon" href="kit/assets/logo-mark.svg">
<link rel="stylesheet" href="kit/tokens/tokens.css"><link rel="stylesheet" href="kit/components/components.css">
<link rel="stylesheet" href="site.css"><link rel="stylesheet" href="results.css"><link rel="stylesheet" href="shuffle.css">
<script defer src="site.js"></script><script defer src="art/game/catalog.js"></script><script defer src="artwork.js"></script>
<script defer src="data/scouts.js"></script><script defer src="data/shuffle142.js"></script><script defer src="shuffle.js"></script></head>
<body class="cb-root"><header data-header></header>
<main class="results-page control-report" id="main">
<section class="cb-container stats-intro"><h1 class="cb-display">Does scouting improve the raid?</h1><p class="cb-lead">{lead}</p>
<nav class="method-nav"><a href="#compare" class="cb-btn cb-btn--small">Inspect a pair</a><a href="downloads/shuffle142-pairs.csv" download class="stats-link">Download 300 pairs</a><a href="#training" class="stats-link">Compare with base Inkling</a></nav></section>
<section class="cb-band board-band"><div class="cb-container"><h2 class="cb-h2">Same target, different map</h2>
<p>Each row covers 60 pairs. Positive gaps favor the correct map. Destruction gaps are in percentage points (pp).</p>
{table(["Task", "Correct", "Shuffled", "Gap"], [shiftrow(names[t], total(t)) for t in names])}
<p id="pairs">With the correct scout, checkpoint 142 earned more stars in <b>{f["wins"]}</b> full raids, tied in <b>{f["ties"]}</b> and earned fewer in <b>{f["losses"]}</b>. Both groups saw the real battle before each spell. On these 12 bases, a correct scout gave no clear full-raid advantage.</p></div></section>
<section id="compare" class="cb-container board-band"><h2 class="cb-h2">Inspect a pair</h2>
<div class="choices"><label>Task<select id="task">{"".join(f'<option value="{t}">{names[t]}</option>' for t in ["full", "army", "scout", "plan", "adapt"])}</select></label>
<label>Target<select id="board"></select></label><label>Seed<select id="seed"></select></label></div>
<p id="target" aria-live="polite"></p><div class="scout-pair">{panel("correct")}{panel("shuffled")}</div>
<p style="margin-top:22px">Maps show starting positions. The Freeze decision happens seven seconds into the raid.</p>
</section>
<section class="cb-band board-band"><div class="cb-container"><h2 class="cb-h2">How did the plan change?</h2>
<p>Swapping the scout changed {a["changed"]} of 60 complete army drafts and {sc["changed"]} of 60 entry directions. Inkling reported the visible Town Hall correctly in all 60 trials. Those coordinates matched the target Town Hall {hall} times with a shuffled scout, compared with 60 on correct scouts. Some villages share the same Town Hall coordinates.</p>
<p>With the fixed army, {p["opening_changed"]} deployment openings changed. Including spell targets, {p["changed"]} plans changed. The single Freeze target changed in {ad["changed"]} trials. In full raids, {f["army_changed"]} drafts and {f["opening_changed"]} openings changed.</p>
<p>An opening includes entry points, troop split, deployment order and spell timing. <a class="stats-link" href="method.html#strategy">How we test strategic reasoning</a></p>
</div></section>
<section id="training" class="cb-container board-band"><h2 class="cb-h2">What changed after training?</h2>
<p>These results use correct maps. Checkpoint 142 trained for one epoch on 192 army drafts and 374 deployment plans from 192 training villages.</p>
{table(["Task", "Base", "SFT 142", "Script"], [original(t) for t in names])}
<p>We replayed the most frequent draft on every base with scripted deployment. It averaged 2.83 stars and 97.89% destruction, ahead of the model’s individual drafts.</p>
<div id="default-army" class="game-roster"><span>11 Electro Dragons</span><span>11 Minions</span></div>
<p>The scout’s air-defense counts were correct at 12 of 240 probes after training, down from 32. Only the entry direction affects scouting raid scores.</p>
<nav class="method-nav"><a href="agents.html?task=army&amp;draft=142" class="cb-btn cb-btn--small">Try the SFT army</a><a href="suite.html" class="stats-link">Base model results</a></nav></section>
<section class="cb-band board-band"><div class="cb-container"><h2 class="cb-h2">How the control works</h2>
<p>We reused the 300 verified checkpoint 142 trials and ran 300 more with a fixed shuffle (247). Each target received a different dev village. We held the simulator seed, model, temperature (1.0), sampling keys, choices and scoring rules fixed. Seeds 17, 29, 53, 71 and 97 vary model decisions.</p>
<p>The model saw the other layout for army selection, scouting and planning. Adaptation showed the other village’s opening at second seven. Full raids used the other layout for drafting and planning, then returned to the real target for all live spell decisions. We replayed every shuffled trial on its original target.</p>
<p>These 12 layouts come from one family. Five seeds measure variation on each layout. One shuffle cannot establish generalization to new families. The 40 held-out bases remain unused.</p>
<nav class="method-nav"><a class="stats-link" href="downloads/shuffle142-paired.json" download>Per-base and seed results</a><a class="stats-link" href="downloads/army142-episodes.jsonl" download>Correct traces</a><a class="stats-link" href="downloads/shuffle142-episodes.jsonl" download>Shuffled traces</a></nav></div></section>
</main><footer data-footer></footer></body></html>"""
(site / "shuffle.html").write_text(page + "\n")
