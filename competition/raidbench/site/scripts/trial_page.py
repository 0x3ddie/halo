"""Build the offline five-trial report without additional network requests."""

from pathlib import Path
import json

dist = Path(__file__).resolve().parents[1] / "dist"
report = json.loads((dist / "downloads/trials.json").read_text())
names = {
    "base": "Base Inkling",
    "tuned": "Tuned Inkling",
    "fixed_air": "Scripted dragons",
    "electro_air": "Electro Air",
    "riders": "Dragon Riders",
    "witch_titan": "Witches and Titans",
    "N": "Always north",
    "E": "Always east",
    "W": "Always west",
    "S": "Always south",
}


def pair(p):
    return f"{p[0]:.2f} ★ &nbsp; {p[1]:.2f}%"


page = (
    (dist / "results.html")
    .read_text()
    .split('<main id="main"')[0]
    .replace("Results |", "Five trials |")
)
page = "\n".join(l for l in page.splitlines() if "<script" not in l or "site.js" in l)
page += """<main id="main" class="results-page"><div class="cb-container stats-intro">
<h1 class="cb-display">Checkpoint 229 trials</h1>
<p class="cb-lead">Tuned Inkling led on army selection when sampling. Base Inkling led on entry selection. A fixed strategy still beat both models in each task.</p>
<nav class="method-nav"><a class="stats-link" href="entry239.html">New checkpoint 239 results</a><a class="cb-btn cb-btn--small" href="downloads/trials.csv" download>Download all picks</a><a class="stats-link" href="downloads/trials.json" download>Summary JSON</a><a class="stats-link" href="results.html">Greedy results</a></nav></div>"""
for task, title, note in [
    (
        "menu",
        "Army selection",
        "Always choosing Electro Air matched the best available army on every board. The two models reversed order compared with greedy decoding.",
    ),
    (
        "direction",
        "Entry selection",
        "South earned two stars on every board. Choosing the best side individually could raise mean destruction to 84.16% at those same two stars.",
    ),
]:
    data = report[task]
    page += f'<section class="cb-container board-breakdown"><h2 class="cb-h2">{title}</h2><p class="cb-lead">{note}</p><div class="stats-scroll" tabindex="0"><table class="breakdown-table"><thead><tr><th>Strategy</th><th>Mean stars</th><th>Destruction</th><th>Exact expectation</th></tr></thead><tbody>'
    for a, r in sorted(data.items(), key=lambda t: t[1]["average"], reverse=True):
        s, d = r["average"]
        page += f'<tr><th scope="row">{names[a]}</th><td>{s:.2f}</td><td>{d:.2f}%</td><td>{pair(r["exact"])}</td></tr>'
    page += '</tbody></table></div><details><summary class="stats-link">Inspect all five seeds</summary><div class="stats-scroll"><table class="breakdown-table"><thead><tr><th>Seed</th><th>Base Inkling</th><th>Tuned Inkling</th></tr></thead><tbody>'
    for i, seed in enumerate(report["seeds"]):
        page += f"<tr><th>{seed}</th><td>{pair(data['base']['trials'][i])}</td><td>{pair(data['tuned']['trials'][i])}</td></tr>"
    page += "</tbody></table></div></details></section>"
page += """<section class="cb-band method-band"><div class="cb-container method-split"><h2 class="cb-h2">What changed between trials?</h2><div class="method-article"><p>Each model made five sampled decisions per development board for each task. We used the four saved legal answer scores at temperature 1.0, with matching random draws for both models. The exact expectation weights each simulated raid by its choice probability.</p><p>All five trials reuse the same 12 boards, battle seeds and controller. Fixed strategies have one measured result per board. Repeated rows make pairing easy and add no independent evidence. The trials measure sampling variability on these maps. They cannot tell us how well the models generalize.</p><a class="stats-link" href="method.html#choices">See the decision protocol</a></div></div></section></main><footer data-footer></footer></body></html>"""
(dist / "trials.html").write_text(page + "\n")
