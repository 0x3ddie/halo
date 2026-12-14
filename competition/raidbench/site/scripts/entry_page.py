"""Render the matched scouting experiment directly from the measured results."""

import json
from trials import DIST

r = json.loads((DIST / "downloads/entry239.json").read_text())
names = {"base": "Base Inkling", "tuned": "Checkpoint 239"}


def pair(p):
    return f"<strong>{p[0]:.2f} ★</strong><span>{p[1]:.2f}%</span>"


def table(title, labels, body):
    return (
        f'<div class="stats-scroll" tabindex="0" role="region" aria-label="{title}"><table class="paired"><thead><tr>'
        + "".join(f'<th scope="col">{x}</th>' for x in labels)
        + "</tr></thead><tbody>"
        + "".join(
            '<tr><th scope="row">'
            + x[0]
            + "</th>"
            + "".join(f"<td>{c}</td>" for c in x[1:])
            + "</tr>"
            for x in body
        )
        + "</tbody></table></div>"
    )


def breakdown(key, labels):
    return table(
        key,
        [
            "Trial" if key == "by_seed" else "Base",
            "Base Inkling",
            "Base shuffled",
            "Checkpoint 239",
            "239 shuffled",
        ],
        [
            [label]
            + [pair(r[a][c][key][i]) for a in names for c in ("correct", "shuffled")]
            for i, label in enumerate(labels)
        ],
    )


def render(finding):
    head = (
        (DIST / "trials.html")
        .read_text()
        .split("<main id=")[0]
        .replace("Five trials |", "Entry-side SFT |")
        .replace(
            "Compare model drafts, fixed armies and entry choices across the same 12 simulated ClashBench development bases.",
            "Compare base Inkling and checkpoint 239 with correct and shuffled scouts.",
        )
    )
    head = head.replace(
        "</head>",
        """<style>
.paired{min-width:570px;font-variant-numeric:tabular-nums}.paired td span{display:block;color:var(--cb-muted);margin-top:4px}
.paired th,.paired td{text-align:left}.paired td strong{white-space:nowrap}
.report .stats-intro{padding-bottom:32px}.report .cb-lead{font-size:clamp(17px,2vw,21px);max-width:52em}
.report .board-band{padding-block:34px}.report h2{margin-bottom:18px}.report p{line-height:1.6;max-width:55em}
.report .stats-scroll{margin:20px auto}.report details{border-block-start:1px solid var(--cb-line);padding-block:6px}
.report details summary{cursor:pointer;display:list-item;font-weight:650;padding:16px 0}.report .board-breakdown{padding-block:40px}
.report .stats-scroll .paired td,.report .stats-scroll .paired th{padding:16px}
.report .stats-scroll .paired th:first-child{position:sticky;left:0;background:white;z-index:1}
@media(max-width:660px){.report .stats-scroll .paired td,.report .stats-scroll .paired th{padding:12px 9px;font-size:14px}
.report .stats-scroll .summary{min-width:0;table-layout:fixed}.report .summary th:first-child{width:34%}
.report .summary th{overflow-wrap:anywhere}.report .summary td strong{white-space:normal}}
</style></head>""",
    )
    rows = []
    for a, n in names.items():
        x = r[a]
        rows.append(
            [
                n,
                pair(x["correct"]["average"]),
                pair(x["shuffled"]["average"]),
                f"<strong>{x['lift'][0]:+.2f} ★</strong><span>{x['lift'][1]:+.2f} pp</span>",
            ]
        )
    scores = table(
        "Paired averages", ["Model", "Correct", "Shuffled", "Gain"], rows
    ).replace('class="paired"', 'class="paired summary"')
    exact = table(
        "Probability-weighted outcomes",
        ["Model", "Correct scout", "Shuffled scout", "Changed picks"],
        [
            [
                n,
                pair(r[a]["correct"]["exact"]),
                pair(r[a]["shuffled"]["exact"]),
                str(r[a]["changed"]) + " of 60",
            ]
            for a, n in names.items()
        ],
    )
    return (
        head
        + f"""<main id="main" class="results-page report"><div class="cb-container stats-intro">
<h1 class="cb-display">Does scouting help?</h1><p class="cb-lead">{finding}</p>
<nav class="method-nav"><a class="cb-btn cb-btn--small" href="downloads/entry239.csv" download>Download 240 decisions</a><a class="stats-link" href="downloads/entry239.json" download>Summary JSON</a><a class="stats-link" href="trials.html">Earlier checkpoint 229</a></nav></div>
<section class="cb-band board-band"><div class="cb-container"><h2 class="cb-h2">Entry choices on 12 bases</h2>
<p>Each cell shows mean stars and destruction across five seeds. Gain subtracts the wrong-map score from the correct-map score. Destruction differences are in percentage points.</p>{scores}
<p>Always entering from the south earned 2.00 stars and 73.35% destruction. Picking the best side for every base would earn 2.00 stars and 84.16% destruction.</p></div></section>
<section class="cb-container board-breakdown"><h2 class="cb-h2">Inspect the comparisons</h2>
<details><summary>Five sampling seeds</summary>{breakdown("by_seed", [str(v) for v in r["seeds"]])}</details>
<details><summary>All 12 target bases</summary>{breakdown("by_board", [f"{i + 1:02} ← {v:02}" for i, v in enumerate(r["scout_for_target"])])}<p>The first number is the target. The second is the scout shown in the shuffled condition.</p></details>
<details><summary>Expected scores and changes in direction</summary>{exact}<p>Expected scores weight all four outcomes by the model’s choice probabilities. Changed picks count paired trials where switching the scout changed the chosen edge.</p></details></section>
<section class="cb-band method-band"><div class="cb-container method-split"><h2 class="cb-h2">What the control tests</h2><div class="method-article"><p>We compared the original Inkling-2-Mini with the adapter trained on 1,909 entry decisions. For each model we measured the four legal direction scores on every scout. We reused those scores in a fixed shuffle with seed 247. Each scout appears exactly once on a different target.</p>
<p>Both conditions use the same target, army, deployment rules and random draws at temperature 1.0. The score comes from the simulated raid for the chosen side on the target base.</p>
<p>These are 12 development layouts and one shuffle. Repeated draws measure sampling variation on those layouts. The 40 held-out bases remain unused.</p><a class="stats-link" href="method.html#choices">Read the protocol</a></div></div></section></main><footer data-footer></footer></body></html>"""
    )


if __name__ == "__main__":
    (DIST / "entry239.html").write_text(
        render(
            "Checkpoint 239 narrowly beat base Inkling on correct maps. Swapping the map changed only 5 of its 60 picks. Its scores barely moved, so this run gives little evidence that the model uses the layout. "
        )
        + "\n"
    )
