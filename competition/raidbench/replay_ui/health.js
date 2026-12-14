// HP is measured at the end of a simulation tick. All comparisons use the
// preceding recorded tick, never the frame that happened to be on screen.
const hpTheme = {
  outline: "#1c171b",
  track: "#352c34",
  healthy: "#91ed42",
  hurt: "#ffca37",
  critical: "#fa5353",
  loss: "#ffc979",
  gain: "#7eeadb",
};
const hpEpsilon = 1e-6,
  hpIndexCache = new WeakMap();
const hpNumber = (v) => (typeof v === "number" && Number.isFinite(v) && v >= 0 ? v : null);
const hpName = (s) =>
  String(s || "")
    .replace(/[_-]/g, " ")
    .replace(/^\w/, (c) => c.toUpperCase());
function healthColor(r) {
  return r <= 0.25 ? hpTheme.critical : r <= 0.5 ? hpTheme.hurt : hpTheme.healthy;
}
function troopCapacity(u) {
  const explicit = hpNumber(u.max_hp);
  if (explicit > 0) return explicit;
  const fromRoster = typeof troopMaxHp === "undefined" ? null : hpNumber(troopMaxHp[u.unit]);
  return fromRoster > 0 ? fromRoster : null;
}
function hpBuildingKey(b) {
  return b.id ?? b.kind + "@" + b.x + "," + b.y;
}
function hpIndices(o) {
  if (o && hpIndexCache.has(o)) return hpIndexCache.get(o);
  const result = { buildings: new Map(), units: new Map(), walls: new Map(), groups: new Map() };
  for (const b of o?.buildings || []) result.buildings.set(hpBuildingKey(b), b);
  for (const u of o?.units || []) {
    result.units.set(u.id, u);
    const location = u.x + "," + u.y;
    if (!result.groups.has(location)) result.groups.set(location, []);
    result.groups.get(location).push(u);
  }
  for (const w of o?.wall_health || []) result.walls.set(w[0] + "," + w[1], w);
  if (o) hpIndexCache.set(o, result);
  return result;
}
const hpChangeCache = new WeakMap();
function changesBetween(prev, o) {
  if (!prev || !o || prev === o) return [];
  const memo = hpChangeCache.get(o);
  if (memo && memo.prev === prev) return memo.rows;
  const old = hpIndices(prev),
    now = hpIndices(o),
    rows = [];
  function add(kind, id, label, x, y, before, after, max_hp, ending) {
    if (hpNumber(before) === null || hpNumber(after) === null || Math.abs(before - after) <= hpEpsilon) return;
    rows.push({
      kind,
      id,
      label,
      x,
      y,
      before,
      after,
      max_hp,
      delta: after - before,
      change: after > before ? "healed" : after === 0 ? ending : "damage",
    });
  }
  for (const [id, b] of now.buildings) {
    const was = old.buildings.get(id);
    if (!was) continue;
    add("building", id, hpName(b.kind), b.x, b.y, was.hp, b.hp, hpNumber(b.max_hp), "destroyed");
  }
  // A unit first seen already wounded took damage on its deployment tick.
  for (const [id, u] of now.units) {
    const cap = troopCapacity(u),
      was = old.units.get(id);
    add("troop", id, hpName(u.unit) + " #" + id, u.x, u.y, was ? was.hp : cap, u.hp, cap, "defeated");
  }
  for (const [id, u] of old.units) {
    if (!now.units.has(id))
      add("troop", id, hpName(u.unit) + " #" + id, u.x, u.y, u.hp, 0, troopCapacity(u), "defeated");
  }
  // A breached wall disappears from wall_health; a legacy frame without that
  // field supplies no evidence of wall damage.
  if (Array.isArray(prev.wall_health) && Array.isArray(o.wall_health)) {
    for (const [id, w] of old.walls) {
      const next = now.walls.get(id),
        cap = typeof wallMax === "undefined" ? null : hpNumber(wallMax.get(id));
      add("wall", id, "Wall", w[0], w[1], w[2], next ? next[2] : 0, cap, "breached");
    }
  }
  hpChangeCache.set(o, { prev, rows });
  return rows;
}
function packHealth(group, prev) {
  const old = hpIndices(prev).units;
  let hp = 0,
    max_hp = 0,
    before = 0,
    knownCap = true,
    knownBefore = true;
  for (const u of group) {
    const cap = troopCapacity(u),
      was = old.get(u.id),
      current = hpNumber(u.hp);
    if (current === null) return { hp: null, max_hp: null, before: null };
    hp += current;
    if (cap === null) knownCap = false;
    else max_hp += cap;
    // A missing previous frame means we cannot infer any change.
    const last = prev ? (was ? hpNumber(was.hp) : cap) : current;
    if (last === null) knownBefore = false;
    else before += last;
  }
  return { hp, max_hp: knownCap && group.length ? max_hp : null, before: knownBefore ? before : null };
}
function drawHpGauge(ctx, cx, top, width, height, hp, maxhp, before, phase) {
  if (!(hpNumber(hp) !== null && maxhp > 0 && Number.isFinite(maxhp))) return;
  const now = clamp(hp / maxhp, 0, 1);
  const previous = before === null || before === undefined ? now : clamp(before / maxhp, 0, 1);
  const visible = clamp(previous + (now - previous) * phase, 0, 1);
  const bx = Math.round(cx - width * 0.5),
    by = Math.round(top),
    w = Math.max(7, Math.round(width)),
    h = Math.max(4, Math.round(height));
  const inner = w - 2,
    innerH = h - 2;
  ctx.fillStyle = hpTheme.outline;
  ctx.fillRect(bx, by, w, h);
  ctx.fillStyle = hpTheme.track;
  ctx.fillRect(bx + 1, by + 1, inner, innerH);
  // Kept for this frame, including when paused or stepping the timeline.
  if (previous > now) {
    ctx.fillStyle = hpTheme.loss;
    ctx.fillRect(bx + 1, by + 1, Math.ceil(inner * previous), innerH);
  }
  if (visible > 0) {
    ctx.fillStyle = healthColor(visible);
    ctx.fillRect(bx + 1, by + 1, Math.max(1, Math.round(inner * visible)), innerH);
  }
  if (visible > previous && now > previous) {
    const from = Math.round(inner * previous),
      to = Math.round(inner * visible);
    ctx.fillStyle = hpTheme.gain;
    ctx.fillRect(bx + 1 + from, by + 1, Math.max(0, to - from), innerH);
  }
}
function drawHealth(o, prev, g, options = {}) {
  const { ctx, x, y, sx, sy, cell } = g;
  const phase = Number.isFinite(options.phase) ? clamp(options.phase, 0, 1) : 1;
  const selected = options.selected || null;
  const old = hpIndices(prev),
    current = hpIndices(o);
  const gaugeH = clamp(cell * 0.32, 4.5, 7);
  const selectedIn = (l, t, w, h) =>
    selected && selected[0] >= l && selected[0] < l + w && selected[1] >= t && selected[1] < t + h;
  for (const [id, b] of current.buildings) {
    const cap = hpNumber(b.max_hp),
      hp = hpNumber(b.hp);
    if (!(cap > 0) || hp === null) continue;
    const before = hpNumber(old.buildings.get(id)?.hp) ?? hp;
    const [l, t, w, h] = box(b);
    if (hp === 0 && before === 0) continue;
    if (hp >= cap && before === hp && !selectedIn(l, t, w, h)) continue;
    const width = Math.min(56, Math.max(cell * 0.92, w * sx * 0.84));
    drawHpGauge(ctx, x(l + w / 2), y(t) + 0.5, width, gaugeH, hp, cap, before, phase);
  }
  if (Array.isArray(o.wall_health)) {
    for (const [id, w] of current.walls) {
      const cap = typeof wallMax === "undefined" ? null : hpNumber(wallMax.get(id)),
        hp = hpNumber(w[2]);
      if (!(cap > 0) || hp === null || hp >= cap) continue;
      const oldHp = hpNumber(old.walls.get(id)?.[2]) ?? hp;
      drawHpGauge(ctx, x(w[0] + 0.5), y(w[1]) + 0.5, sx * 0.87, gaugeH - 1, hp, cap, oldHp, phase);
    }
    for (const e of changesBetween(prev, o)) {
      if (e.change === "breached")
        drawHpGauge(ctx, x(e.x + 0.5), y(e.y) + 0.5, sx * 0.87, gaugeH - 1, 0, e.max_hp, e.before, phase);
    }
  }
  for (const group of current.groups.values()) {
    const u = group[0],
      pool = packHealth(group, prev);
    const width = clamp(sx * 1.25, 12, 32);
    // The bar follows the occupied tile; units that moved are matched by id.
    drawHpGauge(
      ctx,
      x(u.x + 0.5),
      y(u.y + 0.5) - clamp(cell * 0.54, 5.3, 20) * 1.98 - gaugeH - 1,
      width,
      gaugeH,
      pool.hp,
      pool.max_hp,
      pool.before,
      phase,
    );
  }
}
