//! Base layouts in the goofygoblins placement format: tile anchors on a 44x44 grid, x right and y down.

use serde::Deserialize;
use std::collections::BTreeMap;
use std::path::Path;

pub const GRID: i64 = 44;
/// The placement id of a defending hero on its banner (its `mode` names the hero).
pub const HERO_BANNER: &str = "hero-banner";

#[derive(Debug, Clone, Deserialize)]
pub struct Placement {
    #[serde(rename = "defId")]
    pub id: String,
    pub x: i64,
    pub y: i64,
    #[serde(default)]
    pub mode: Option<String>,
    #[serde(default)]
    pub facing: Option<i64>,
    /// Clan Castle troops as "2x84-2x58": counts and troop ids (GlobalID - 4000000).
    #[serde(default)]
    pub troops: Option<String>,
    /// The object's level (1-based, the export's level rows); None: the highest level the export keeps for this Town
    /// Hall. A layout's `levels` map fills it in when the placement itself has none.
    #[serde(default)]
    pub level: Option<usize>,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(from = "RawLayout")]
pub struct Layout {
    pub name: String,
    pub buildings: Vec<Placement>,
}

/// A layout as stored: the placements, and optionally a `levels` map keyed "defId@x,y" (the real set's layouts),
/// whose null entries are levels that could not be read.
#[derive(Deserialize)]
struct RawLayout {
    #[serde(default)]
    name: String,
    buildings: Vec<Placement>,
    #[serde(default)]
    levels: BTreeMap<String, Option<usize>>,
}

impl From<RawLayout> for Layout {
    fn from(raw: RawLayout) -> Self {
        let mut buildings = raw.buildings;
        if !raw.levels.is_empty() {
            for p in buildings.iter_mut().filter(|p| p.level.is_none()) {
                p.level = raw.levels.get(&format!("{}@{},{}", p.id, p.x, p.y)).copied().flatten();
            }
        }
        Layout { name: raw.name, buildings }
    }
}

/// Layout mode names that select a building's alternate attack mode (the table's Alt* columns), by layout id.
const ALTERNATE_MODES: &[(&str, &str)] = &[
    ("x-bow", "ground-air"),
    ("inferno-tower", "multi"),
    ("mortar", "burst"),
    ("multi-gear-tower", "fast-attack"),
    ("archer-tower", "fast-attack"),
    ("cannon", "burst"),
];

/// Layout mode names that are the building's normal mode, by layout id.
const NORMAL_MODES: &[(&str, &str)] = &[
    ("x-bow", "ground"),
    ("inferno-tower", "single"),
    ("mortar", "mortar"),
    ("multi-gear-tower", "long-range"),
    ("archer-tower", "long-range"),
];

impl Placement {
    /// Whether the placement's mode is the building's alternate attack mode: `Ok(false)` without a mode or with a
    /// normal-mode name, `Err` with a mode name the simulator does not know (the caller falls back to normal mode).
    pub fn alternate_mode(&self) -> Result<bool, String> {
        let Some(mode) = self.mode.as_deref() else { return Ok(false) };
        let key = (self.id.as_str(), mode);
        if ALTERNATE_MODES.contains(&key) {
            Ok(true)
        } else if NORMAL_MODES.contains(&key) {
            Ok(false)
        } else {
            Err(format!("mode '{mode}' not simulated, default mode used"))
        }
    }
}

impl Layout {
    pub fn load(path: &Path) -> Result<Self, String> {
        let text = std::fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
        serde_json::from_str(&text).map_err(|e| format!("{}: {e}", path.display()))
    }
}

impl Layout {
    /// The base under one of the eight symmetries of the grid. Each footprint is a square (the export's Width, see
    /// [`crate::eval::footprint`]) that keeps its size and lands where its moved square does; walls stay 1x1; facings
    /// turn with the grid. Order, ids, modes and troops are kept.
    pub fn transformed(&self, data: &crate::data::GameData, sym: crate::eval::Sym) -> Layout {
        let mut widths: std::collections::HashMap<String, i64> = std::collections::HashMap::new();
        let mut out = self.clone();
        for p in &mut out.buildings {
            let w = *widths.entry(p.id.clone()).or_insert_with(|| crate::eval::footprint(data, &p.id));
            (p.x, p.y) = sym.tile(p.x, p.y, w);
            p.facing = p.facing.map(|f| sym.facing(f));
        }
        out
    }
}
