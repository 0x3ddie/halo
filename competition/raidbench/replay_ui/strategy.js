// Native map integers denote tile centers. Only v2 recordings opt into these layers.
const spellRadii = __SPELL_RADII__;
const firstSiegeFrame = frames.findIndex((f) => f.action?.type === "deploy_siege");
const isStrategy = (o) => Boolean(o?.loadout && o?.strategic_reserves);
const spellInk = {
  lightning: "#ebdc58",
  healing: "#f4c34f",
  rage: "#af4ff4",
  jump: "#84ea58",
  freeze: "#70dafa",
  clone: "#46dfc1",
  invisibility: "#e6eafa",
  recall: "#55d5cf",
  revive: "#f88d7a",
  totem: "#e49353",
  heroic: "#eecc74",
  poison: "#d37c3d",
  earthquake: "#de944b",
  haste: "#e44fb1",
  skeleton: "#ded6ce",
  bat: "#9360cd",
  overgrowth: "#65ba48",
  ice_block: "#78c4ee",
  angry: "#ec644c",
};
const defenderName = (k) => (k === "defending_longshot" ? "Longshot" : title(k));
function spellAreas(o, action) {
  const zones = (o.spell_state?.active || []).map((a) => ({ ...a, instant: false }));
  if (
    action?.type === "cast" &&
    !zones.some((a) => a.spell === action.spell && a.x === action.x && a.y === action.y)
  )
    zones.push({ spell: action.spell, x: action.x, y: action.y, instant: true });
  return zones
    .map((a) => ({ ...a, radius: a.radius_tiles ?? spellRadii[a.spell] }))
    .filter((a) => Number.isFinite(a.radius) && a.radius > 0 && Number.isFinite(a.x) && Number.isFinite(a.y));
}
function spellFields(o, action, g) {
  const { ctx: c, x, y, sx, sy, cell } = g;
  for (const a of spellAreas(o, action)) {
    const ink = spellInk[a.spell] || "#9ab2ff";
    c.save();
    c.beginPath();
    c.rect(x(0), y(0), sx * o.width, sy * o.height);
    c.clip();
    c.beginPath();
    c.ellipse(x(a.x + 0.5), y(a.y + 0.5), sx * a.radius, sy * a.radius, 0, 0, Math.PI * 2);
    c.fillStyle = ink + "36";
    c.fill();
    c.lineWidth = Math.max(2, cell * 0.15);
    c.strokeStyle = "#28362a";
    c.stroke();
    c.lineWidth = Math.max(1.25, cell * 0.09);
    c.strokeStyle = ink;
    if (a.instant) c.setLineDash([cell * 0.4, cell * 0.2]);
    c.stroke();
    c.restore();
  }
}
function defendingPacks(o, g) {
  const groups = new Map(),
    c = g.ctx;
  for (const u of o.defenders || []) {
    if (!(u.hp > 0)) continue;
    const key = u.x + "," + u.y;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(u);
  }
  for (const [key, pack] of groups) {
    const u = pack[0],
      dx = hpIndices(o).groups.has(key) ? 0.35 * g.cell : 0;
    const px = g.x(u.x + 0.5) + dx,
      py = g.y(u.y + 0.5),
      r = g.cell * 0.7;
    c.save();
    c.beginPath();
    c.moveTo(px, py - r);
    c.lineTo(px + r, py);
    c.lineTo(px, py + r);
    c.lineTo(px - r, py);
    c.closePath();
    c.fillStyle = "#702f35";
    c.fill();
    c.strokeStyle = "#fff3d3";
    c.lineWidth = Math.max(1, g.cell * 0.1);
    c.stroke();
    drawTroopPack(pack, { ...g, x: (n) => g.x(n) + dx });
    // This shield stays in front of the sprite, including on a shared combat tile.
    const tx = px - r * 0.73,
      ty = py - r * 0.76,
      sz = r * 0.47;
    c.beginPath();
    c.moveTo(tx - sz, ty - sz * 0.73);
    c.lineTo(tx + sz, ty - sz * 0.73);
    c.lineTo(tx + sz, ty + sz * 0.1);
    c.lineTo(tx, ty + sz);
    c.lineTo(tx - sz, ty + sz * 0.1);
    c.closePath();
    c.fillStyle = "#a43740";
    c.fill();
    c.strokeStyle = "#fff7e9";
    c.lineWidth = Math.max(1, sz * 0.25);
    c.stroke();
    c.restore();
  }
}
function strategyAction(a, o, prev) {
  if (!a) return "Scouting";
  const from = " from " + a.side + ", slot " + a.slot;
  switch (a.type) {
    case "cast":
      return (
        "Cast " +
        (a.source === "cc_spells" ? "donated " : "home ") +
        title(a.spell) +
        " at (" +
        a.x +
        ", " +
        a.y +
        ")"
      );
    case "deploy_hero": {
      const pet = o.loadout?.heroes?.[a.hero];
      return "Deploy " + title(a.hero) + (pet ? " with " + title(pet) : "") + from;
    }
    case "deploy_siege":
      return "Deploy " + title(o.loadout?.siege || "siege machine") + from;
    case "open_siege":
      return "Open siege machine and release reinforcements";
    case "deploy_cc":
      return "Deploy Clan Castle reinforcements" + from;
    case "deploy_recalled": {
      const n = prev?.spell_state?.recalled?.length;
      return "Redeploy " + (n ? n + " recalled " + (n === 1 ? "unit" : "units") : "recalled units") + from;
    }
    case "deploy":
      return "Deploy " + a.count + " × " + pretty(a.unit) + from;
    case "wait":
      return "Wait";
    default:
      return title(a.type);
  }
}
function reserveBlock(parent, label, entries) {
  if (!entries.length) return;
  const block = append(parent, "div", "reserve-block");
  append(block, "h3", null, label);
  for (const [name, value] of entries) {
    const row = append(block, "div", "row reserve-row");
    append(row, "span", null, name);
    append(row, "b", null, value);
  }
}
function strategyArmy(o, action, prev) {
  const army = el("army"),
    load = o.loadout,
    stock = o.strategic_reserves,
    troops = o.units || [];
  const reserve = (label, picked, left) =>
    reserveBlock(
      army,
      label,
      Object.entries(picked || {})
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([kind, initial]) => [title(kind), (left?.[kind] ?? 0) + " / " + initial]),
    );
  reserve("Camp troops", load.army, o.remaining);
  reserve("Clan Castle troops", load.cc_troops, stock.cc_troops);
  reserve("Home spells", load.spells, stock.spells);
  reserve("Donated spells", load.cc_spells, stock.cc_spells);
  const recalled = o.spell_state?.recalled || [];
  reserveBlock(
    army,
    "Heroes and pets",
    Object.entries(load.heroes || {}).map(([h, p]) => [
      title(h) + (p ? " with " + title(p) : ""),
      Object.hasOwn(stock.heroes || {}, h)
        ? "In reserve"
        : (o.fallen_heroes || []).includes(h)
          ? "Fallen"
          : recalled.some((u) => u.unit === h)
            ? "Recalled"
            : troops.some((u) => u.unit === h)
              ? "On field"
              : "Deployed",
    ]),
  );
  if (load.siege)
    reserveBlock(army, "Siege machine", [
      [
        title(load.siege),
        o.siege_remaining
          ? "In reserve"
          : troops.some((u) => u.id === o.siege_unit_id)
            ? "On field"
            : firstSiegeFrame >= 0 && firstSiegeFrame <= index
              ? "Spent"
              : "Unused",
      ],
    ]);
  if (recalled.length) {
    const counts = new Map();
    for (const u of recalled) counts.set(u.unit, (counts.get(u.unit) || 0) + 1);
    reserveBlock(
      army,
      "Ready to redeploy",
      [...counts].map(([k, n]) => [title(k), n]),
    );
  }
  txt("strategyDecision", strategyAction(action, o, prev));
  txt("active", troops.length + " attacking, " + (o.defenders || []).length + " defending");
  const field = el("strategyEffects");
  field.replaceChildren();
  for (const a of spellAreas(o, action)) {
    const row = append(field, "div", "spell-row");
    append(row, "span", null, title(a.spell) + (a.instant ? " cast" : ""));
    append(
      row,
      "small",
      null,
      a.radius + " tile radius",
    );
    append(row, "small", null, a.instant
      ? "This second"
      : Math.max(0, Math.ceil(a.ends_at_s - (o.ticks || 0))) + "s left",
    );
    if (row.style.setProperty) row.style.setProperty("--ink", spellInk[a.spell] || "#9ab2ff");
  }
}
function strategyDetail(o, prev, x, y, info) {
  for (const u of o.defenders || []) {
    if (u.x !== x || u.y !== y || !(u.hp > 0)) continue;
    append(
      info,
      "div",
      null,
      "Defending " +
        defenderName(u.unit) +
        " #" +
        u.id +
        " (" +
        hpText(u.hp) +
        " / " +
        hpText(u.max_hp) +
        " HP)",
    );
    const old = prev?.defenders?.find((a) => a.id === u.id);
    meter(info, u.hp, u.max_hp, old?.hp ?? u.hp, "tilebar");
  }
  for (const a of spellAreas(o, frames[index].action))
    if (Math.hypot(x - a.x, y - a.y) <= a.radius)
      append(
        info,
        "div",
        null,
        title(a.spell) + (a.instant ? " cast" : " area") + " (" + a.radius + " tile radius)",
      );
}
function strategyChanges(prev, o) {
  const recalled = new Set((o.spell_state?.recalled || []).map((u) => u.id)),
    returned = new Set((prev?.spell_state?.recalled || []).map((u) => u.id));
  const changes = changesBetween(prev, o).filter(
    (r) => r.kind !== "troop" || !((r.change === "defeated" && recalled.has(r.id)) || returned.has(r.id)),
  );
  if (!prev) return changes;
  const now = new Map((o.defenders || []).map((u) => [u.id, u])),
    was = new Map((prev.defenders || []).map((u) => [u.id, u]));
  for (const [id, u] of new Map([...was, ...now])) {
    const after = now.get(id)?.hp ?? 0,
      before = was.get(id)?.hp ?? u.max_hp;
    if (Number.isFinite(after) && Number.isFinite(before) && before !== after)
      changes.push({
        kind: "defender",
        id,
        label: "Defending " + defenderName(u.unit) + " #" + id,
        x: u.x,
        y: u.y,
        before,
        after,
        max_hp: u.max_hp,
        delta: after - before,
        change: after === 0 ? "defeated" : after > before ? "healed" : "damage",
      });
  }
  return changes;
}
