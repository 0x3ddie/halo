let index = 0,
  timer = null,
  raf = null,
  selection = hall ? [hall.x, hall.y] : null,
  expanded = false;
let zoom = 1,
  focus = null;
const bars = el("bars"),
  bctx = bars.getContext("2d");
const latestDeploy = [];
let lastDeploy = null;
for (const f of frames) {
  if (f.action?.type === "deploy") lastDeploy = f.action;
  latestDeploy.push(lastDeploy);
}
const labelFor = (b) => (b.kind === "guardian_shrine_longshot" ? "Longshot" : title(b.kind));
const titleName =
  replay.family === "central_cc_longshot"
    ? "Central CC & Longshot"
    : title(replay.family || first.id || "Raid replay");
const runName = replay.model
  ? String(replay.model)
      .split("/")
      .pop()
      .replace(/[-_]/g, " ")
      .replace(/\b\w/g, (c) => c.toUpperCase())
  : replay.policy === "west"
    ? "Fixed west"
    : replay.policy === "search"
      ? "Opening search"
      : replay.policy === "fixed_strategy" ? "Scripted raid" : "Simulated raid";
function txt(k, v) {
  el(k).textContent = String(v);
}
function append(parent, tag, cls, value) {
  const n = d.createElement(tag);
  if (cls) n.className = cls;
  if (value !== undefined) n.textContent = value;
  parent.appendChild(n);
  return n;
}
function hpText(n) {
  return Number.isFinite(n) ? String(Math.ceil(n)) : "?";
}
function meter(parent, now, cap, before = now, cls = "") {
  if (!(cap > 0)) return;
  const track = append(parent, "span", "hp-track " + cls);
  track.setAttribute("aria-hidden", "true");
  if (before > now) {
    const old = append(track, "span", "hp-past");
    old.style.width = 100 * clamp(before / cap, 0, 1) + "%";
  }
  const part = append(track, "span", "hp-rem");
  part.style.width = 100 * clamp(now / cap, 0, 1) + "%";
  part.style.background = healthColor(now / cap);
}
function sortedChanges(prev, o) {
  const rank = { building: 0, wall: 1, troop: 2, defender: 3 };
  return [...(isStrategy(o) ? strategyChanges(prev,o) : changesBetween(prev, o))].sort(
    (a, b) => rank[a.kind] - rank[b.kind] || Math.abs(b.delta) - Math.abs(a.delta),
  );
}
const starFrames = [];
for (let i = 1; i <= last; i++) {
  if (frames[i].observation.stars > frames[i - 1].observation.stars) starFrames.push(i);
}
const hits = [];
let fallbackHit = null;
for (let i = 1; i <= last; i++) {
  const changes = changesBetween(frames[i - 1].observation, frames[i].observation);
  const hit = changes.find((v) => v.kind === "building" && v.delta < 0 && v.after > 0);
  if (!fallbackHit && changes.length) fallbackHit = { i, item: changes[0] };
  if (hit) hits.push({ i, item: hit });
}
if (!hits.length && fallbackHit) hits.push(fallbackHit);
function showChanges(o, prev) {
  const parent = el("changes");
  parent.replaceChildren();
  const rows = sortedChanges(prev, o);
  if (!rows.length) {
    append(parent, "p", "small", prev ? "No health changed this second." : "No troops deployed yet.");
    return;
  }
  for (const c of rows.slice(0, expanded ? rows.length : 3)) {
    const row = append(parent, "button", "health-row");
    row.type = "button";
    row.setAttribute(
      "aria-label",
      c.label +
        " at (" +
        c.x +
        ", " +
        c.y +
        "), " +
        hpText(c.before) +
        " to " +
        hpText(c.after) +
        " HP. Inspect tile.",
    );
    const top = append(row, "span", "health-title");
    append(top, "span", "health-name", title(c.label));
    append(top, "span", "change-hp", hpText(c.before) + " → " + hpText(c.after) + " HP");
    meter(row, c.after, c.max_hp, c.before);
    row.addEventListener("click", () => {
      stop();
      selection = [c.x, c.y];
      if (zoom > 1) focus = selection;
      render(index);
    });
  }
  if (rows.length > 3) {
    const more = append(
      parent,
      "button",
      "more",
      expanded ? "Show fewer" : "Show " + (rows.length - 3) + " more",
    );
    more.type = "button";
    more.addEventListener("click", () => {
      stop();
      expanded = !expanded;
      showChanges(o, prev);
    });
  }
}
function detail(o, prev) {
  const info = el("cellInfo");
  info.replaceChildren();
  if (!selection) {
    txt("cellTitle", "Select a tile");
    return;
  }
  const [x, y] = selection;
  txt("cellTitle", "Cell (" + x + ", " + y + ")");
  const b = (o.buildings || []).find((v) => contains(v, x, y));
  if (b) {
    append(info, "strong", "", labelFor(b));
    append(info, "div", "", hpText(b.hp) + " / " + hpText(b.max_hp) + " HP");
    const old = hpIndices(prev).buildings.get(hpBuildingKey(b));
    meter(info, b.hp, b.max_hp, old?.hp ?? b.hp, "tilebar");
    if (b.footprint)
      append(
        info,
        "div",
        "",
        b.footprint[2] + "×" + b.footprint[3] + " tiles starting at (" + b.footprint.slice(0, 2).join(", ") + ")",
      );
  }
  const key = x + "," + y,
    w = hpIndices(o).walls.get(key);
  if (w) {
    append(info, "div", "", "Wall with " + hpText(w[2]) + " HP");
    meter(info, w[2], wallMax.get(key), hpIndices(prev).walls.get(key)?.[2] ?? w[2], "tilebar");
  } else if (wallMax.has(key)) append(info, "div", "", "Breached wall (0 HP)");
  for (const u of hpIndices(o).groups.get(key) || []) {
    const cap = troopCapacity(u);
    append(
      info,
      "div",
      "",
      pretty(u.unit) + " #" + u.id + " (" + hpText(u.hp) + (cap ? " / " + hpText(cap) : "") + " HP)",
    );
    meter(info, u.hp, cap, hpIndices(prev).units.get(u.id)?.hp ?? cap, "tilebar");
  }
  if (isStrategy(o)) strategyDetail(o,prev,x,y,info);
  for (const [side, slots] of Object.entries(o.zones || {})) {
    slots.forEach((p, i) => {
      if (x === p[0] && y === p[1]) append(info, "div", "", "Troop entry " + side + i);
    });
  }
  if (!info.childNodes.length) append(info, "div", "", "Grass outside the troop entry tiles");
}
function geometry(o) {
  const sx = (canvas.width - 2 * pad) / o.width,
    sy = (canvas.height - 2 * pad) / o.height;
  return { ctx, canvas, pad, sx, sy, cell: Math.min(sx, sy), x: (v) => pad + v * sx, y: (v) => pad + v * sy };
}
function camera(g) {
  if (!focus || zoom === 1) return { z: 1, l: 0, t: 0 };
  const cw = canvas.width,
    ch = canvas.height;
  return {
    z: zoom,
    l: clamp(g.x(focus[0] + 0.5) - cw / (2 * zoom), 0, cw * (1 - 1 / zoom)),
    t: clamp(g.y(focus[1] + 0.5) - ch / (2 * zoom), 0, ch * (1 - 1 / zoom)),
  };
}
function applyCamera(context, c) {
  context.setTransform(c.z, 0, 0, c.z, -c.z * c.l, -c.z * c.t);
}
function cancelTween() {
  if (raf !== null) {
    cancelAnimationFrame(raf);
    raf = null;
  }
}
function paint(o, prev, animate) {
  cancelTween();
  if (!ctx || !bctx) return;
  const g = geometry(o),
    cam = camera(g);
  applyCamera(ctx, cam);
  drawField(o, g);
  drawEntries(o, g, frames[index].action);
  const structures = [...(o.buildings || [])].sort((a, b) => {
    const fa = box(a), fb = box(b);
    return fa[1] + fa[3] - fb[1] - fb[3];
  });
  for (const b of structures) drawStructure(b, g);
  if (isStrategy(o)) spellFields(o,frames[index].action,g);
  for (const group of hpIndices(o).groups.values()) drawTroopPack(group, g);
  if (isStrategy(o)) defendingPacks(o,g);
  function layer(phase) {
    bctx.setTransform(1, 0, 0, 1, 0, 0);
    bctx.clearRect(0, 0, bars.width, bars.height);
    applyCamera(bctx, cam);
    drawHealth(o, prev, { ...g, ctx: bctx }, { phase, selected: selection });
    if (!selection) return;
    const [ax, ay] = selection,
      b = (o.buildings || []).find((v) => contains(v, ax, ay)),
      [l, t, w, h] = b ? box(b) : [ax, ay, 1, 1];
    const sign = [g.x(l) + 0.7, g.y(t) + 0.7, w * g.sx - 1.4, h * g.sy - 1.4];
    bctx.strokeStyle = "#263b25";
    bctx.lineWidth = 2.8;
    bctx.strokeRect(...sign);
    bctx.strokeStyle = "#fff3c4";
    bctx.lineWidth = 1.45;
    bctx.strokeRect(...sign);
  }
  const canTween =
    animate &&
    prev &&
    typeof requestAnimationFrame === "function" &&
    !(typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches) &&
    changesBetween(prev, o).length;
  if (!canTween) {
    layer(1);
    return;
  }
  const startTime = performance.now(),
    duration = 300 / Number(el("speed").value || 1);
  layer(0);
  const tick = (now) => {
    const t = clamp((now - startTime) / duration, 0, 1);
    layer(t);
    raf = t < 1 ? requestAnimationFrame(tick) : null;
  };
  raf = requestAnimationFrame(tick);
}
function render(i, animate = false) {
  const next = clamp(Math.round(Number(i) || 0), 0, last);
  if (next !== index) expanded = false;
  index = next;
  const { observation: o, action: a } = frames[index],
    prev = frames[index - 1]?.observation,
    n = o.units?.length || 0;
  const stars = clamp(o.stars || 0, 0, 3);
  txt("stars", "★".repeat(stars) + "☆".repeat(3 - stars));
  el("stars").setAttribute("aria-label", stars + " of 3 stars");
  txt("percent", Number(o.destruction_pct || 0).toFixed(1) + "%");
  txt(
    "destroyed",
    (o.destroyed ?? 0) + " of " + (o.total_buildings ?? o.buildings?.length ?? 0) + " buildings destroyed",
  );
  txt("clock", (o.ticks ?? index) + " / " + (frames[last].observation.ticks ?? last) + " s");
  txt(
    "action",
    !a
      ? "Scouting"
      : a.type === "deploy"
        ? "Deploy " + a.count + " × " + pretty(a.unit) + " from " + a.side + ", slot " + a.slot
        : a.type === "wait"
          ? "Wait"
          : pretty(a.type),
  );
  const dep = latestDeploy[index];
  txt(
    "active",
    n +
      " active, " +
      Object.values(o.remaining || {}).reduce((s, k) => s + k, 0) +
      " in reserve" +
      (a?.type === "wait" && dep
        ? ". Last deployed " +
          dep.count +
          " × " +
          pretty(dep.unit) +
          " from " +
          dep.side +
          ", slot " +
          dep.slot
        : ""),
  );
  const counts = new Map();
  for (const u of o.units || []) counts.set(u.unit, (counts.get(u.unit) || 0) + 1);
  const army = el("army");
  army.replaceChildren();
  if (isStrategy(o)) strategyArmy(o,a,prev);
  else for (const type of [
    ...new Set([...Object.keys(replay.army || {}), ...Object.keys(o.remaining || {}), ...counts.keys()]),
  ].sort()) {
    const row = append(army, "div", "row"),
      nm = append(row, "span", "troop-name", title(type));
    const color = type.includes("witch")
      ? fieldPalette.witch
      : type.includes("yeti")
        ? fieldPalette.yeti
        : fieldPalette.troop;
    if (Object.hasOwn(wikiCatalog, type) && nm.style.setProperty) {
      nm.className += " has-art";
      nm.style.setProperty("--portrait", 'url("' + wikiCatalog[type].data + '")');
    }
    if (nm.style.setProperty) nm.style.setProperty("--troop", color);
    append(row, "b", null, (counts.get(type) || 0) + " / " + (o.remaining?.[type] || 0));
  }
  el("nextStar").disabled = !starFrames.some((frame) => frame > index);
  el("progress").max = last;
  el("progress").value = index;
  el("prev").disabled = index === 0;
  el("next").disabled = index === last;
  el("play").disabled = last === 0;
  if (index === last && timer !== null) {
    clearInterval(timer);
    timer = null;
    txt("play", "Play");
  }
  txt("zoom", zoom === 1 ? "Zoom in" : "Full map");
  el("zoom").setAttribute("aria-pressed", zoom === 1 ? "false" : "true");
  showChanges(o, prev);
  detail(o, prev);
  paint(o, prev, animate);
}
function stop() {
  if (timer !== null) {
    clearInterval(timer);
    timer = null;
  }
  txt("play", "Play");
  if (raf !== null) {
    cancelTween();
    paint(frames[index].observation, frames[index - 1]?.observation, false);
  }
}
function start() {
  if (!last) return;
  if (index === last) render(0);
  stop();
  txt("play", "Pause");
  timer = setInterval(() => render(index + 1, true), 1000 / Number(el("speed").value || 1));
}
el("play").addEventListener("click", () => (timer === null ? start() : stop()));
el("prev").addEventListener("click", () => {
  stop();
  render(index - 1);
});
el("next").addEventListener("click", () => {
  stop();
  render(index + 1);
});
el("progress").addEventListener("input", (e) => {
  stop();
  render(e.target.value);
});
el("speed").addEventListener("change", () => {
  if (timer !== null) start();
});
el("zoom").addEventListener("click", () => {
  const o = frames[index].observation,
    change = sortedChanges(frames[index - 1]?.observation, o)[0],
    u = o.units?.[0];
  focus = change ? [change.x, change.y] : u ? [u.x, u.y] : selection || [o.width / 2, o.height / 2];
  zoom = zoom === 1 ? 2 : 1;
  render(index);
});
el("nextStar").addEventListener("click", () => {
  const frame = starFrames.find((i) => i > index);
  if (frame !== undefined) {
    stop();
    render(frame);
  }
});
el("hit").disabled = !hits.length;
el("hit").addEventListener("click", () => {
  const h = hits.find((v) => v.i > index) || hits[0];
  if (!h) return;
  stop();
  selection = [h.item.x, h.item.y];
  focus = selection;
  zoom = 2;
  render(h.i);
});
canvas.addEventListener("click", (e) => {
  const r = canvas.getBoundingClientRect(),
    g = geometry(frames[index].observation);
  const cam = camera(g),
    x = Math.floor((((e.clientX - r.left) * canvas.width) / r.width / cam.z + cam.l - pad) / g.sx),
    y = Math.floor((((e.clientY - r.top) * canvas.height) / r.height / cam.z + cam.t - pad) / g.sy),
    o = frames[index].observation;
  if (x >= 0 && x < o.width && y >= 0 && y < o.height) {
    selection = [x, y];
    render(index);
  }
});
canvas.addEventListener("keydown", (e) => {
  const delta = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
  if (!delta) return;
  e.preventDefault();
  const o = frames[index].observation,
    p = selection || [0, 0];
  selection = [clamp(p[0] + delta[0], 0, o.width - 1), clamp(p[1] + delta[1], 0, o.height - 1)];
  if (zoom > 1) focus = selection;
  render(index);
});
if (isStrategy(first)) {
  el("strategyDecision").hidden=false;
  el("action").hidden=true;
  el("strategyLegend").hidden=false;
  el("strategyEffects").hidden=false;
  txt("armyHint","In reserve / drafted");
}
txt("raidTitle", titleName);
d.title = titleName + " raid replay";
append(el("meta"), "span", null, runName);
append(el("meta"), "span", null, "Seed " + (replay.seed ?? 0));
const initial = typeof location === "undefined" ? null : /^#t=(\d+)(&zoom=2)?$/.exec(location.hash);
const initialIndex = clamp(initial ? Number(initial[1]) : 0, 0, last);
if (initial?.[2]) {
  const e = sortedChanges(frames[initialIndex - 1]?.observation, frames[initialIndex].observation)[0];
  if (e) {
    focus = selection = [e.x, e.y];
    zoom = 2;
  }
}
render(initialIndex);

loadWikiArt();
