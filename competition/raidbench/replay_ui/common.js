"use strict";
const d = document,
  el = (id) => d.getElementById(id),
  replay = JSON.parse(el("replay").textContent),
  frames = replay.frames,
  last = frames.length - 1,
  first = frames[0].observation;
const canvas = el("board"),
  ctx = canvas.getContext("2d"),
  pad = 24;
const troopMaxHp = __TROOP_MAX_HP__;
const pretty = (s) => String(s ?? "").replace(/[_-]/g, " ");
const title = (s) => pretty(s).replace(/\b\w/g, (c) => c.toUpperCase());
const box = (b) => b.footprint || [b.x, b.y, 1, 1];
const contains = (b, x, y) => {
  const [l, t, w, h] = box(b);
  return x >= l && x < l + w && y >= t && y < t + h;
};
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const wallMax = new Map((first.wall_health || []).map(([x, y, hp]) => [x + "," + y, hp])),
  hall = (first.buildings || []).find((b) => b.kind === "town_hall");
