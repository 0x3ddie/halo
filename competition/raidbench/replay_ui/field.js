// Tile-centered terrain, connected walls and village artwork for the replay grid.
const fieldPalette = {
  grass: "#8fba4b",
  grassLight: "#96c052",
  turfEdge: "#6a923a",
  verge: "#385432",
  entry: "#a8ff54",
  entryEdge: "#174d29",
  wall: "#a5a294",
  wallEdge: "#464a44",
  gold: "#efba44",
  elixir: "#df69c3",
  townHall: "#e3ae4e",
  castle: "#8496a2",
  witch: "#ab63d7",
  yeti: "#67cce9",
  troop: "#ef9856",
};
function fieldPoly(c, fill, points, stroke = null, sw = 1) {
  c.beginPath();
  c.moveTo(...points[0]);
  for (let i = 1; i < points.length; i++) c.lineTo(...points[i]);
  c.closePath();
  if (fill) {
    c.fillStyle = fill;
    c.fill();
  }
  if (stroke) {
    c.strokeStyle = stroke;
    c.lineWidth = sw;
    c.stroke();
  }
}
function fieldDisc(c, px, py, rx, ry, fill, stroke = null, sw = 1) {
  c.beginPath();
  if (rx === ry) c.arc(px, py, rx, 0, 2 * Math.PI);
  else c.ellipse(px, py, rx, ry, 0, 0, 2 * Math.PI);
  c.fillStyle = fill;
  c.fill();
  if (stroke) {
    c.strokeStyle = stroke;
    c.lineWidth = sw;
    c.stroke();
  }
}
// N, E, S, W use bits 1, 2, 4, 8, shared with wall_topology.py.
function wallTiles(rows) {
  const live = new Map();
  for (const [x, y, hp] of rows) {
    if (hp === undefined || hp > 0) live.set(x + "," + y, [x, y]);
  }
  return [...live.values()].map(([x, y]) => [x, y,
    (live.has(x + "," + (y - 1)) ? 1 : 0) | (live.has((x + 1) + "," + y) ? 2 : 0) |
    (live.has(x + "," + (y + 1)) ? 4 : 0) | (live.has((x - 1) + "," + y) ? 8 : 0)]);
}

function drawWalls(o, g) {
  const {ctx: c, x, y, sx, sy, cell} = g;
  const tiles = wallTiles(o.wall_health ?? o.walls ?? []);
  if (!tiles.length) return;
  const wiki = wikiImages.has("wall");
  // Draw every filled course across the whole network before the next one.
  // Continuous masonry at the same width through bends and junctions makes
  // a missing tile readable even at full-map scale. No diagonal shortcuts.
  c.save();
  c.lineCap = "round";
  c.lineJoin = "round";
  const courses = wiki
    ? [[0.16, 0.77, "#66883c"], [0.09, 0.76, "#392f23"], [0.07, 0.68, "#6b5836"],
       [-0.07, 0.68, "#ac914d"], [-0.11, 0.54, "#514b3d"], [-0.12, 0.37, "#746c54"]]
    : [[0.16, 0.77, "#66883c"], [0.09, 0.76, "#474a40"], [0.07, 0.68, "#77796a"],
       [-0.07, 0.68, "#c3bea0"], [-0.11, 0.54, "#8d9180"], [-0.12, 0.37, "#abae99"]];
  for (const [offset, width, color] of courses) {
    c.strokeStyle = color;
    c.lineWidth = cell * width;
    c.beginPath();
    for (const [col, row, mask] of tiles) {
      const u = x(col + 0.5), v = y(row + 0.5) + cell * offset;
      if (mask & 2) { c.moveTo(u, v); c.lineTo(u + sx, v); }
      if (mask & 4) { c.moveTo(u, v); c.lineTo(u, v + sy); }
    }
    c.stroke();
  }
  c.restore();
  for (const [col, row, mask] of tiles) {
    const u = x(col + 0.5), v = y(row + 0.5);
    const straight = mask === 5 || mask === 10;
    // The field sprite depicts one upright. Use full-height pillars for posts,
    // gates and junctions; smaller inlaid coping stones articulate straight runs.
    if (straight) {
      if (wiki) {
        const img = wikiImages.get("wall"), iw = img.naturalWidth, ih = img.naturalHeight;
        const cw = mask === 5 ? cell * 0.45 : cell * 0.23;
        const ch = mask === 5 ? cell * 0.23 : cell * 0.45;
        c.drawImage(img, iw * 0.22, ih * 0.11, iw * 0.56, ih * 0.19,
          u - cw / 2, v - cell * 0.11 - ch / 2, cw, ch);
      } else {
        c.fillStyle = "#757867";
        if (mask === 5) c.fillRect(u - cell * 0.22, v - cell * 0.11, cell * 0.44, cell * 0.055);
        else c.fillRect(u, v - cell * 0.34, cell * 0.055, cell * 0.44);
      }
    } else if (!fitWiki(c, "wall", u, v + cell * 0.42, cell * 0.86, cell * 0.94)) {
      c.fillStyle = "#565a4c";
      c.fillRect(u - cell * 0.30, v - cell * 0.37, cell * 0.60, cell * 0.75);
      c.fillStyle = "#a7aa95";
      c.fillRect(u - cell * 0.30, v - cell * 0.37, cell * 0.60, cell * 0.49);
      c.fillStyle = "#d0c7a1";
      c.fillRect(u - cell * 0.23, v - cell * 0.31, cell * 0.46, cell * 0.055);
    }
  }
}

function drawField(o, g) {
  const { ctx: c, canvas, x, y, sx, sy, cell } = g,
    p = fieldPalette;
  const left = x(0),
    top = y(0),
    w = sx * o.width,
    h = sy * o.height;
  c.fillStyle = p.verge;
  c.fillRect(0, 0, canvas.width, canvas.height);
  c.fillStyle = "#283c25";
  c.fillRect(left - 3, top - 2, w + 6, h + 7);
  c.fillStyle = p.turfEdge;
  c.fillRect(left - 2, top - 2, w + 4, h + 5);
  c.fillStyle = p.grass;
  c.fillRect(left, top, w, h);
  // Alternating mown squares are deliberately subtle; the luminous arrow pads are the legal entries.
  c.fillStyle = p.grassLight;
  for (let row = 0; row < o.height; row++)
    for (let col = row & 1; col < o.width; col += 2) c.fillRect(x(col), y(row), sx + 0.15, sy + 0.15);
  // Small deterministic blades give flat lawn some grain without competing with combat.
  if (o.width > 12) {
    for (let row = 0; row < o.height; row++)
      for (let col = 0; col < o.width; col++) {
        const k = (row * 337 + col * 163 + row * col * 17) % 29;
        if (k < 3) {
          const u = x(col + (k + 2) * 0.16),
            v = y(row + 0.58);
          c.strokeStyle = "#779f43";
          c.lineWidth = Math.max(0.55, cell * 0.045);
          c.beginPath();
          c.moveTo(u - cell * 0.09, v - cell * 0.09);
          c.lineTo(u, v);
          c.lineTo(u + cell * 0.03, v - cell * 0.14);
          c.stroke();
        }
      }
  }
  drawWalls(o, g);
  c.fillStyle = "#deedce";
  c.textAlign = "center";
  c.textBaseline = "middle";
  c.font = "bold " + Math.min(13, Math.max(9, top * 0.6)) + "px system-ui";
  const marginX = left * 0.46,
    marginY = top * 0.48;
  for (const [a, u, v] of [
    ["N", left + w / 2, marginY],
    ["S", left + w / 2, top + h + marginY],
    ["W", marginX, top + h / 2],
    ["E", left + w + marginX, top + h / 2],
  ])
    c.fillText(a, u, v);
}
function drawEntries(o, g, action) {
  const { ctx: c, x, y, sx, sy, cell } = g;
  for (const [side, slots] of Object.entries(o.zones || {})) {
    const dirs = { N: [0, 1], S: [0, -1], E: [-1, 0], W: [1, 0] },
      dir = dirs[side];
    if (!dir) continue;
    for (let i = 0; i < slots.length; i++) {
      const [col, row] = slots[i],
        u = x(col),
        v = y(row);
      const active = action?.type === "deploy" && action.side === side && action.slot === i;
      const cx = u + sx * 0.5,
        cy = v + sy * 0.5,
        dx = dir[0],
        dy = dir[1];
      const pv = (a, b) => [cx + (a * dx - b * dy) * sx, cy + (a * dy + b * dx) * sy];
      c.fillStyle = fieldPalette.entryEdge;
      c.fillRect(u + 0.3, v + 0.3, sx - 0.6, sy - 0.6);
      const edge = Math.min(2, cell * 0.12);
      c.fillStyle = active ? "#ffda57" : fieldPalette.entry;
      c.fillRect(u + edge, v + edge, sx - 2 * edge, sy - 2 * edge);
      fieldPoly(c, active ? "#6e4417" : fieldPalette.entryEdge, [
        pv(0.3, 0),
        pv(-0.12, 0.27),
        pv(-0.12, 0.09),
        pv(-0.3, 0.09),
        pv(-0.3, -0.09),
        pv(-0.12, -0.09),
        pv(-0.12, -0.27),
      ]);
      if (active) {
        c.strokeStyle = "#ffdf62";
        c.lineWidth = Math.max(1.5, cell * 0.115);
        c.strokeRect(u - 1.1, v - 1.1, sx + 2.2, sy + 2.2);
      }
    }
  }
}
function drawStructure(b, g) {
  const { ctx: c, x, y, sx, sy, cell } = g,
    [l, t, w, h] = box(b);
  const ox = x(l),
    oy = y(t),
    bw = sx * w,
    bh = sy * h;
  if (b.hp > 0 && fitWiki(c, b.kind, ox + bw / 2, oy + bh * 0.98, bw * 0.98, bh * 1.04)) return;
  // Local shapes use a 32-square design surface so one-tile fixtures and native footprints share the artwork.
  const nx = (n) => ox + (bw * n) / 32,
    ny = (n) => oy + (bh * n) / 32;
  const rect = (x0, y0, ww, hh, col) => {
    c.fillStyle = col;
    c.fillRect(nx(x0), ny(y0), (bw * ww) / 32, (bh * hh) / 32);
  };
  const poly = (a, col, edge = null, sw = 1) =>
    fieldPoly(
      c,
      col,
      a.map(([px, py]) => [nx(px), ny(py)]),
      edge,
      (sw * Math.min(bw, bh)) / 32,
    );
  const disc = (px, py, rx, ry, col, edge = null, sw = 1) =>
    fieldDisc(c, nx(px), ny(py), (bw * rx) / 32, (bh * ry) / 32, col, edge, (sw * Math.min(bw, bh)) / 32);
  const beam = (a, b, col, sw) => {
    c.strokeStyle = col;
    c.lineWidth = Math.max(0.45, (Math.min(bw, bh) * sw) / 32);
    c.beginPath();
    c.moveTo(nx(a[0]), ny(a[1]));
    c.lineTo(nx(b[0]), ny(b[1]));
    c.stroke();
  };
  const text = (s, px, py, size, col) => {
    c.fillStyle = col;
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.font = "800 " + Math.max(5, Math.min(26, (Math.min(bw, bh) * size) / 32)) + "px system-ui";
    c.fillText(s, nx(px), ny(py));
  };
  if (b.hp <= 0) {
    poly(
      [
        [3, 22],
        [9, 15],
        [24, 13],
        [30, 19],
        [25, 26],
        [11, 28],
      ],
      "#879a50",
    );
    poly(
      [
        [6, 22],
        [10, 15],
        [15, 16],
        [16, 22],
        [10, 24],
      ],
      "#706e5e",
    );
    poly(
      [
        [17, 20],
        [22, 14],
        [27, 18],
        [25, 22],
      ],
      "#a29b81",
    );
    text("×", 16, 20, 9, "#514d3f");
    return;
  }
  const kind = String(b.kind || ""),
    stroke = "#514e40";
  const slab = (top, face, light) => {
    poly(
      [
        [3, 9],
        [8, 5],
        [24, 5],
        [29, 9],
        [29, 23],
        [25, 28],
        [8, 28],
        [3, 24],
      ],
      face,
      stroke,
      0.7,
    );
    poly(
      [
        [3, 9],
        [8, 5],
        [24, 5],
        [29, 9],
        [29, 20],
        [25, 24],
        [8, 24],
        [3, 20],
      ],
      top,
    );
    beam([5, 9], [9, 6.5], light, 1.4);
    beam([8.8, 6.5], [23.5, 6.5], light, 1.4);
  };
  const roof = (main, shade, shine) => {
    poly(
      [
        [5, 14],
        [12, 7],
        [22, 7],
        [27, 14],
        [27, 19],
        [5, 19],
      ],
      shade,
      stroke,
      0.65,
    );
    poly(
      [
        [5, 14],
        [12, 7],
        [21, 7],
        [25, 14],
      ],
      main,
    );
    beam([12, 8], [20, 8], shine, 1.2);
    rect(8, 18, 16, 5, shade);
    rect(13, 19, 5, 5, "#554438");
  };
  // Compact shadow under each footprint gives walls and structures a common sun direction.
  poly(
    [
      [5, 11],
      [9, 8],
      [27, 8],
      [31, 12],
      [31, 24],
      [26, 30],
      [9, 30],
      [5, 26],
    ],
    "#729044",
  );
  if (kind === "town_hall") {
    slab("#676967", "#484b49", "#a7a48d");
    for (const px of [5, 23]) {
      rect(px, 8, 5, 15, "#383e40");
      rect(px, 8, 5, 3, "#d9a94c");
      rect(px, 20, 5, 3, "#ba8b3e");
    }
    poly(
      [
        [7, 14],
        [12, 6],
        [20, 6],
        [25, 14],
        [21, 18],
        [10, 18],
      ],
      "#383e44",
      stroke,
      0.8,
    );
    poly(
      [
        [7, 14],
        [12, 6],
        [16, 4],
        [21, 6],
        [17, 13],
      ],
      "#595d60",
    );
    poly(
      [
        [16, 4],
        [21, 6],
        [25, 14],
        [18, 13],
      ],
      "#42464e",
    );
    beam([8, 15], [24, 15], "#efbc53", 2);
    poly(
      [
        [12, 17],
        [20, 17],
        [20, 23],
        [16, 26],
        [12, 23],
      ],
      "#bc8e43",
    );
    text("H", 16, 20.5, 8, "#fff2ad");
    return;
  }
  if (kind === "clan_castle") {
    slab("#93a0a1", "#59636a", "#cbccba");
    for (const px of [5, 21]) {
      rect(px, 10, 6, 12, "#67747d");
      rect(px, 8, 7, 4, "#3c494f");
      for (const n of [0, 4.5]) rect(px + n, 6, 2.5, 4, "#a7b1b1");
    }
    rect(11, 12, 10, 9, "#84919a");
    poly(
      [
        [12, 13],
        [20, 13],
        [20, 18],
        [16, 22],
        [12, 18],
      ],
      "#7956aa",
      "#ead37c",
    );
    return;
  }
  if (kind.includes("guardian") || kind === "monolith") {
    slab("#aaa99a", "#676e6a", "#cfcaab");
    poly(
      [
        [7, 19],
        [15, 5],
        [21, 8],
        [25, 20],
        [17, 25],
      ],
      kind.includes("guardian") ? "#427d69" : "#5d4e77",
      stroke,
      0.75,
    );
    poly(
      [
        [15, 5],
        [17, 21],
        [7, 19],
      ],
      kind.includes("guardian") ? "#79b69b" : "#a37eb7",
    );
    if (kind.includes("guardian")) {
      disc(17, 15, 5, 5, "#326951", "#efca64", 1.6);
      beam([17, 11], [17, 19], "#f9e9a7", 1);
      beam([13, 15], [21, 15], "#f9e9a7", 1);
    }
    return;
  }
  if (/(?:elixir|gold|storage|mine|collector|drill)/.test(kind)) {
    const gold = kind.includes("gold"),
      dark = kind.includes("dark"),
      light = gold ? "#ffe08a" : dark ? "#a895cd" : "#ffc6ee",
      body = gold ? "#e8b342" : dark ? "#65516f" : "#df72c7",
      deep = gold ? "#9a773c" : dark ? "#424155" : "#966091";
    slab("#b3a37a", "#786746", "#dace9c");
    if (gold) {
      if (kind.includes("mine")) {
        roof("#9c7751", "#725537", "#d8ac71");
        poly(
          [
            [10, 23],
            [10, 18],
            [13, 14],
            [20, 14],
            [23, 18],
            [23, 23],
          ],
          "#4e493c",
        );
      }
      for (const [px, py] of kind.includes("mine")
        ? [
            [13, 23],
            [19, 23],
            [17, 20],
          ]
        : [
            [8, 19],
            [14, 19],
            [20, 19],
            [11, 15],
            [17, 15],
            [14, 11],
          ]) {
        poly(
          [
            [px - 1, py],
            [px + 1, py - 3],
            [px + 5, py - 3],
            [px + 6, py],
            [px + 4, py + 1],
          ],
          body,
          deep,
          0.6,
        );
        beam([px + 1, py - 2], [px + 5, py - 2], light, 0.8);
      }
    } else {
      disc(16, 21, 9, 4, deep);
      disc(16, 15, 8, 8, body, deep, 1.6);
      poly(
        [
          [8.3, 17],
          [23.7, 17],
          [22, 21],
          [19, 23],
          [13, 23],
          [10, 21],
        ],
        deep,
      );
      disc(13.5, 12, 2.4, 1.4, light);
      if (!kind.includes("storage") && kind !== "storage") {
        beam([23, 21], [24, 11], "#725c4c", 2);
        beam([24, 11], [20, 9], "#725c4c", 2);
      }
    }
    return;
  }
  if (/cannon|mortar|bomb_tower|gear_tower|spiky_tower/.test(kind)) {
    slab("#9f9274", "#716951", "#d6bc83");
    disc(16, 19, 9, 5, "#4c4f50");
    disc(16, 16, 8, 6, "#767e7b", "#454a47", 0.7);
    if (/mortar|bomb_tower/.test(kind)) {
      disc(16, 13, 7, 7, "#ab9671", "#494d4b", 1.6);
      disc(16, 13, 4.5, 4.5, "#404448");
      disc(15.2, 12.6, 2.8, 2.7, "#292e32");
    } else {
      poly(
        [
          [12, 15],
          [20, 7],
          [25, 10],
          [18, 19],
        ],
        "#41494b",
        "#343b39",
      );
      beam([16, 13], [22, 8], "#a6aba5", 2.2);
      beam([19.1, 8.8], [24, 12.8], "#747c79", 2);
      disc(14, 17, 3.5, 3.5, "#93998c", "#50544c");
    }
    return;
  }
  if (/inferno|firecracker|firespitter|skyfire/.test(kind)) {
    slab("#94897d", "#6b6258", "#bcab88");
    poly(
      [
        [8, 21],
        [12, 11],
        [20, 11],
        [24, 21],
        [20, 24],
        [11, 24],
      ],
      "#4d5055",
      stroke,
    );
    rect(11, 19, 10, 2, "#c39449");
    if (kind.includes("firecracker")) {
      for (const px of [12, 19]) {
        rect(px - 2, 9, 4, 9, "#a04439");
        poly(
          [
            [px - 3, 10],
            [px, 5],
            [px + 3, 10],
          ],
          "#efb757",
        );
        rect(px - 2, 15, 4, 2, "#e4d5a0");
      }
    } else {
      disc(16, 14, 6, 4, "#cb823d");
      poly(
        [
          [12, 14],
          [14, 8],
          [16, 11],
          [18, 4],
          [21, 11],
          [19, 16],
        ],
        "#ea8040",
        "#975331",
        0.65,
      );
      poly(
        [
          [15, 14],
          [17, 9],
          [19, 14],
        ],
        "#ffe579",
      );
    }
    return;
  }
  if (/air_defense|air_sweeper/.test(kind)) {
    slab("#a29980", "#706d5e", "#c8bc91");
    for (const [px, py] of [
      [11, 17],
      [20, 17],
      [16, 12],
    ]) {
      poly(
        [
          [px - 2.8, py + 4],
          [px - 2.8, py - 2],
          [px, py - 7],
          [px + 2.8, py - 2],
          [px + 2.8, py + 4],
        ],
        "#5f6b73",
        stroke,
        0.65,
      );
      poly(
        [
          [px - 2.5, py - 2],
          [px, py - 7],
          [px + 2.5, py - 2],
        ],
        "#cd6851",
      );
      rect(px - 2.6, py, 5.2, 1.5, "#e8ce83");
    }
    return;
  }
  if (/tesla|wizard|spell_tower|laboratory|spell_factory/.test(kind)) {
    const lightning = kind.includes("tesla"),
      magic = lightning ? "#91ceef" : "#ca99e6";
    slab("#93938d", "#656b67", "#c2c3ab");
    poly(
      [
        [8, 22],
        [12, 11],
        [20, 11],
        [24, 22],
        [20, 24],
        [12, 24],
      ],
      lightning ? "#56747f" : "#8e719d",
      stroke,
      0.8,
    );
    for (const yy of [17, 20]) beam([12, yy], [20.5, yy], lightning ? "#d0b877" : "#c0a5cc", 1);
    if (lightning) {
      beam([16, 16], [16, 7], "#b89352", 2.5);
      for (const yy of [9, 12, 15]) beam([13, yy], [19, yy - 1], magic, 1.7);
    } else {
      disc(16, 11, 6, 5, "#9561ae", "#655473");
      disc(14.5, 9.5, 2.7, 1.5, magic);
    }
    return;
  }
  if (/x_bow|archer|tower/.test(kind) || (b.dps > 0 && !kind.includes("hut"))) {
    slab("#a39a84", "#756e58", "#d0c39d");
    poly(
      [
        [9, 22],
        [12, 11],
        [20, 11],
        [24, 22],
        [19, 24],
        [12, 24],
      ],
      "#7c7362",
      stroke,
    );
    rect(8, 10, 16, 5, "#797961");
    rect(8, 9, 16, 3, "#aca98b");
    const bx = kind === "x_bow";
    beam([10, 13], [20, 8], bx ? "#66472f" : "#795545", 2.0);
    poly(
      [
        [10, 9],
        [12, 12],
        [17, 15],
        [22, 15],
        [20, 13],
        [15, 12],
      ],
      "#c5a66c",
    );
    beam([10.5, 9], [22, 15], "#524c40", 0.75);
    beam([14, 15], [20, 8], "#594b3c", 1.1);
    return;
  }
  if (kind.includes("camp")) {
    slab("#b1a17a", "#83734e", "#d5c18e");
    beam([9, 23], [21, 18], "#624b37", 3);
    beam([11, 17], [22, 23], "#78513b", 3);
    poly(
      [
        [11, 19],
        [12, 12],
        [15, 15],
        [17, 6],
        [21, 15],
        [18, 21],
        [14, 21],
      ],
      "#dc8141",
      stroke,
      0.55,
    );
    poly(
      [
        [14, 19],
        [16, 13],
        [18, 17],
        [17, 20],
      ],
      "#ffe079",
    );
    return;
  }
  const timber = kind.includes("hut"),
    workshop = /workshop|blacksmith|station/.test(kind),
    barrack = kind.includes("barracks");
  slab(timber ? "#aa956c" : "#a79e8b", timber ? "#79654b" : "#797568", timber ? "#d9c08b" : "#cac4ac");
  roof(
    barrack ? "#b95d4c" : workshop ? "#77a3a2" : timber ? "#bc8f5a" : "#858fa8",
    barrack ? "#884f43" : workshop ? "#577878" : timber ? "#886544" : "#637188",
    barrack ? "#e9a07a" : workshop ? "#a7cccc" : "#d3bb93",
  );
  if (workshop) {
    rect(20, 6, 4, 7, "#595a54");
    rect(19, 5.5, 6, 2, "#84857b");
  }
}
function drawTroopPack(group, g) {
  if (!group.length) return;
  const { ctx: c, x, y, cell } = g,
    u = group[0],
    px = x(u.x + 0.5),
    py = y(u.y + 0.5),
    r = clamp(cell * 0.54, 5.3, 20);
  const types = [...new Set(group.map((k) => k.unit))];
  const drawPawn = (unit, ux, uy, rr) => {
    if (wikiImages.has(unit)) {
      fieldDisc(c, ux, uy + rr * 0.52, rr * 0.85, rr * 0.35, "#38582e", "#f5dda4", 0.75);
      fitWiki(c, unit, ux, uy + rr * 0.82, rr * 2.48, rr * 2.62);
      return;
    }
    const witch = unit.includes("witch"),
      yeti = unit.includes("yeti"),
      fly = /dragon|balloon|hound|minion/.test(unit);
    const col = witch ? fieldPalette.witch : yeti ? fieldPalette.yeti : fly ? "#e17b52" : fieldPalette.troop;
    fieldDisc(c, ux, uy + rr * 0.25, rr * 1.03, rr * 0.8, "#40503d");
    fieldDisc(c, ux, uy, rr, rr, col, "#fcf4ca", Math.max(0.8, rr * 0.15));
    const q = (a, b) => [ux + a * rr, uy + b * rr],
      poly = (coords, fill) =>
        fieldPoly(
          c,
          fill,
          coords.map(([a, b]) => q(a, b)),
        );
    if (witch) {
      poly(
        [
          [-0.78, 0.45],
          [-0.62, -0.35],
          [0.08, -0.88],
          [0.58, -0.41],
          [0.78, 0.42],
          [0.04, 0.78],
        ],
        "#694183",
      );
      poly(
        [
          [-0.5, -0.06],
          [0.06, -0.46],
          [0.49, -0.05],
          [0.32, 0.32],
          [-0.31, 0.34],
        ],
        "#3d3451",
      );
      fieldDisc(c, ux - 0.19 * rr, uy + 0.03 * rr, rr * 0.085, rr * 0.095, "#f1ffd3");
      fieldDisc(c, ux + 0.19 * rr, uy + 0.03 * rr, rr * 0.085, rr * 0.095, "#f1ffd3");
    } else if (yeti) {
      poly(
        [
          [-0.83, -0.19],
          [-0.82, -0.82],
          [-0.32, -0.5],
          [0, -0.83],
          [0.35, -0.51],
          [0.85, -0.81],
          [0.79, -0.14],
          [0.48, 0.3],
          [-0.42, 0.34],
        ],
        "#e5f9fb",
      );
      fieldDisc(c, ux, uy + 0.14 * rr, rr * 0.48, rr * 0.34, "#4788a1");
      fieldDisc(c, ux, uy + 0.24 * rr, rr * 0.22, rr * 0.11, "#245466");
    } else if (fly) {
      poly(
        [
          [-0.8, -0.35],
          [-0.06, -0.03],
          [0.75, -0.52],
          [0.55, 0.15],
          [0, 0.68],
          [-0.53, 0.22],
        ],
        "#884738",
      );
    } else {
      poly(
        [
          [-0.55, -0.39],
          [0.55, -0.39],
          [0.48, 0.22],
          [0, 0.62],
          [-0.48, 0.22],
        ],
        "#7d5337",
      );
    }
  };
  if (types.length === 1) drawPawn(types[0], px, py, r);
  else {
    drawPawn(types[0], px - r * 0.66, py - r * 0.13, r * 0.94);
    drawPawn(types[1], px + r * 0.58, py + r * 0.16, r * 0.94);
  }
  if (group.length > 1) {
    const bx = px + r * 0.86,
      by = py + r * 0.5,
      br = Math.max(3.5, r * 0.58);
    fieldDisc(c, bx, by, br, br, "#293c43", "#fff6c5", 0.8);
    c.fillStyle = "#fff9df";
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.font = "bold " + Math.max(6, br * 1.65) + "px system-ui";
    c.fillText(String(group.length), bx, by);
  }
}
