//! Search over the whole attack: what to bring (heroes, their equipment and pets, the Grand Warden's mode, spells, a
//! siege machine, Clan Castle troops and spells) and how to use it (hero deploys and ability timing, spell casts, the
//! siege and Clan Castle deploys, troop drops).
//!
//! A [`Space`] lists the choices for one base. Choices are categorical variables and timings and places are real
//! genes; a [`Candidate`] holds one value for each. [`Space::decode`] turns a candidate into a [`Plan`] (army plus
//! actions) and records which variables the plan used. The cross-entropy search ([`search_attack`]) samples
//! candidates from a [`Dist`], scores them, keeps the elites and refits: categorical probabilities toward the elites'
//! picks, mixed with a uniform floor so no option dies out, and Gaussians toward the elites' values. A variable an
//! elite did not use (a hero it left home, an empty spell slot) is left out of that variable's refit. The first
//! population holds meta templates ([`Space::templates`]) a Town Hall 18 player would try with a Dragon army.
//!
//! Spells are aimed at a scouted building (a categorical over the visible non-wall buildings) plus a small offset in
//! tiles; heroes, the siege machine and the Clan Castle troops come down at an edge point relative to an anchor gene
//! that the troop groups share, so a whole attack moves together when the anchor moves. Every point a decoded plan
//! holds is the centre of a half-tile deploy cell ([`super::cell_centre`]), where an SFT answer writes it, and its
//! actions are in time order, as an answer lists them, so the plan the search scores is the answer as written.

use super::{cell_centre, evaluate_on, split_counts, Army, DeployZone, Rng, MAX_DROP_TICK};
use crate::ability::EquipmentSpec;
use crate::army::{Action, ArmyCaps, HeroLoadout, HeroMode, Loadout, SpellSource, When};
use crate::battle::{Battle, Deploy, Plan};
use crate::data::{GameData, Section};
use crate::layout::{Layout, GRID};
use crate::rules::{ms_to_ticks, TICKS_PER_SECOND, TILE};
use crate::spec::{SpellSpec, TroopSpec};
use serde::Serialize;
use std::collections::BTreeMap;

/// Ticks per second, as f64 for gene arithmetic.
const SEC: f64 = TICKS_PER_SECOND as f64;
/// Latest hero deploy, siege deploy and Clan Castle deploy, ticks.
pub const MAX_HERO_TICK: f64 = 90.0 * SEC;
/// Latest spell cast, ticks.
pub const MAX_CAST_TICK: f64 = 160.0 * SEC;
/// Longest wait from a hero's deploy to its ability press (the "after deploy" trigger), ticks.
pub const MAX_ABILITY_DELAY: f64 = 120.0 * SEC;
/// An open-siege delay past this (ticks after the siege deploy) means "never open": the cargo comes out when the
/// machine is destroyed or reaches its target.
pub const OPEN_NEVER_AFTER: f64 = 60.0 * SEC;
/// How far (tiles) a spell may land from the centre of the building it is aimed at.
pub const MAX_SPELL_OFFSET: f64 = 4.0;
/// Most spell slots a space opens for camp or Clan Castle spells (an export without an army block is unlimited).
pub const MAX_SPELL_SLOTS: usize = 16;
/// Clan Castle troops are chosen as up to this many kinds: each fills what room it can, in order.
pub const CC_TROOP_KINDS: usize = 2;
/// Weight of the meta templates' picks in the first categorical probabilities (the rest is uniform).
pub const TEMPLATE_PRIOR: f64 = 0.5;
/// Length of the walk round the map edge that DeployZone::point takes (one unit per side): the anchor's period.
pub const EDGE_PERIOD: f64 = 4.0;
/// Share of every population after the first made of mutants of the best candidate so far (local search around the
/// incumbent, which the cross-entropy samples alone rarely beat once a template leads).
pub const MUTANT_SHARE: f64 = 0.25;
/// A mutant moves each real variable by this many of its Gaussian's current sd (times a standard normal draw).
pub const MUTANT_STEP: f64 = 0.5;
/// A mutant redraws each categorical variable from its current distribution with this probability.
pub const MUTANT_REDRAW: f64 = 0.15;

/// How a hero's ability button is pressed.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
pub enum Trigger {
    /// A fixed delay after the hero's deploy.
    AfterDeploy,
    /// Once the hero's hit points fall below a percent.
    HpBelow,
    /// Once destruction reaches a percent.
    PercentAtLeast,
    /// Once the attacking units on the field fall below a percent of their summed hit points.
    ArmyHpBelow,
}

pub const TRIGGERS: [Trigger; 4] = [Trigger::AfterDeploy, Trigger::HpBelow, Trigger::PercentAtLeast, Trigger::ArmyHpBelow];

/// A categorical distribution over `p.len()` options.
#[derive(Clone, Debug, Serialize)]
pub struct Categorical {
    pub p: Vec<f64>,
}

impl Categorical {
    pub fn uniform(n: usize) -> Self {
        Categorical { p: vec![1.0 / n.max(1) as f64; n.max(1)] }
    }

    pub fn sample(&self, rng: &mut Rng) -> usize {
        let mut u = rng.uniform();
        for (k, &p) in self.p.iter().enumerate() {
            if u < p {
                return k;
            }
            u -= p;
        }
        self.p.len() - 1
    }

    /// Move toward the frequencies of `picks`: p = keep * p + (1 - keep) * freq, then mix with the uniform
    /// distribution, p = (1 - floor) * p + floor / n, so every option keeps at least floor / n. Without picks the
    /// distribution stays as it is.
    pub fn refit(&mut self, picks: &[usize], keep: f64, floor: f64) {
        if picks.is_empty() {
            return;
        }
        let n = self.p.len() as f64;
        let mut freq = vec![0.0; self.p.len()];
        for &k in picks {
            freq[k] += 1.0 / picks.len() as f64;
        }
        for (p, f) in self.p.iter_mut().zip(freq) {
            *p = (1.0 - floor) * (keep * *p + (1.0 - keep) * f) + floor / n;
        }
    }

    /// The most likely option (the lowest index on a tie).
    pub fn mode(&self) -> usize {
        (0..self.p.len()).fold(0, |best, k| if self.p[k] > self.p[best] { k } else { best })
    }
}

/// A real gene's search distribution, sampled within [lo, hi].
#[derive(Clone, Debug, Serialize)]
pub struct Gaussian {
    pub name: String,
    pub mean: f64,
    pub sd: f64,
    pub min_sd: f64,
    pub lo: f64,
    pub hi: f64,
    /// 0 for a gene on a line; otherwise the gene lives on a circle this long (the anchor, EDGE_PERIOD), and refits
    /// average round the circle.
    pub period: f64,
}

impl Gaussian {
    fn new(name: impl Into<String>, mean: f64, sd: f64, min_sd: f64, lo: f64, hi: f64) -> Self {
        Gaussian { name: name.into(), mean, sd, min_sd, lo, hi, period: 0.0 }
    }

    pub fn sample(&self, rng: &mut Rng) -> f64 {
        (self.mean + self.sd * rng.normal()).clamp(self.lo, self.hi)
    }

    /// `v` moved by whole periods to lie nearest `centre` (unchanged on a line).
    fn nearest(&self, v: f64, centre: f64) -> f64 {
        if self.period > 0.0 {
            v - self.period * ((v - centre) / self.period).round()
        } else {
            v
        }
    }

    /// mean = keep * mean + (1 - keep) * the values' mean; sd likewise toward their spread, at least min_sd.
    /// On a circle the values are first moved by whole periods to lie nearest their circular mean (the old mean when
    /// they have none, being spread evenly round), and the old mean to lie nearest theirs, so that elites either side
    /// of the point where the circle wraps average to that point and not to the far side. Without values the gene
    /// stays as it is.
    pub fn refit(&mut self, values: &[f64], keep: f64) {
        if values.is_empty() {
            return;
        }
        let n = values.len() as f64;
        let centre = if self.period > 0.0 {
            let turn = std::f64::consts::TAU / self.period;
            let (sin, cos) = values.iter().fold((0.0, 0.0), |(s, c), v| (s + (v * turn).sin(), c + (v * turn).cos()));
            if sin.hypot(cos) > 1e-9 * n {
                sin.atan2(cos) / turn
            } else {
                self.mean
            }
        } else {
            0.0
        };
        let m = values.iter().map(|&x| self.nearest(x, centre)).sum::<f64>() / n;
        let v = values.iter().map(|&x| (self.nearest(x, centre) - m).powi(2)).sum::<f64>() / n;
        self.mean = keep * self.nearest(self.mean, m) + (1.0 - keep) * m;
        self.sd = (keep * self.sd + (1.0 - keep) * v.sqrt()).max(self.min_sd);
    }
}

/// One value per categorical variable and per real gene of a space.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Candidate {
    pub cats: Vec<usize>,
    pub reals: Vec<f64>,
}

/// A decoded candidate: its plan, and the variables the plan used (None: not used). A categorical value may differ
/// from the candidate's when the pick could not be honoured (a spell that no longer fits, a pet already taken): it is
/// what the plan did, and that is what the refit learns from.
#[derive(Clone, Debug, Serialize)]
pub struct Decoded {
    pub plan: Plan,
    pub cats: Vec<Option<usize>>,
    pub reals: Vec<Option<f64>>,
}

/// The search distribution over a space.
#[derive(Clone, Debug, Serialize)]
pub struct Dist {
    pub cats: Vec<Categorical>,
    pub reals: Vec<Gaussian>,
}

impl Dist {
    pub fn sample(&self, rng: &mut Rng) -> Candidate {
        let cats = self.cats.iter().map(|c| c.sample(rng)).collect();
        let reals = self.reals.iter().map(|g| g.sample(rng)).collect();
        Candidate { cats, reals }
    }

    /// A candidate near `c`: each real moved by MUTANT_STEP of its sd (kept in range), each categorical redrawn with
    /// probability MUTANT_REDRAW.
    pub fn mutate(&self, c: &Candidate, rng: &mut Rng) -> Candidate {
        let cats = self.cats.iter().zip(&c.cats).map(|(d, &v)| if rng.uniform() < MUTANT_REDRAW { d.sample(rng) } else { v }).collect();
        let reals = self.reals.iter().zip(&c.reals).map(|(g, &v)| (v + MUTANT_STEP * g.sd * rng.normal()).clamp(g.lo, g.hi)).collect();
        Candidate { cats, reals }
    }

    /// Refit every variable on the elites that used it.
    pub fn refit(&mut self, elites: &[&Decoded], keep: f64, floor: f64) {
        for (k, c) in self.cats.iter_mut().enumerate() {
            let picks: Vec<usize> = elites.iter().filter_map(|d| d.cats[k]).collect();
            c.refit(&picks, keep, floor);
        }
        for (k, g) in self.reals.iter_mut().enumerate() {
            let values: Vec<f64> = elites.iter().filter_map(|d| d.reals[k]).collect();
            g.refit(&values, keep);
        }
    }

    /// Start the categorical probabilities from the templates' picks: TEMPLATE_PRIOR of their frequencies, the rest
    /// uniform, then the floor.
    pub fn prior(&mut self, templates: &[&Decoded], floor: f64) {
        for (k, c) in self.cats.iter_mut().enumerate() {
            let picks: Vec<usize> = templates.iter().filter_map(|d| d.cats[k]).collect();
            if !picks.is_empty() {
                *c = Categorical::uniform(c.p.len());
                c.refit(&picks, 1.0 - TEMPLATE_PRIOR, floor);
            }
        }
    }

    /// The candidate made of every variable's most likely value: categorical modes and Gaussian means.
    pub fn mode(&self) -> Candidate {
        Candidate { cats: self.cats.iter().map(Categorical::mode).collect(), reals: self.reals.iter().map(|g| g.mean).collect() }
    }
}

/// A hero the search may bring, with what it may carry.
#[derive(Clone, Debug, Serialize)]
pub struct HeroOptions {
    pub name: String,
    /// Equipment sets it may carry: every combination of its ItemSlotCount legal pieces (fewer if it has fewer).
    pub equipment: Vec<Vec<String>>,
    pub pets: Vec<Option<String>>,
    pub modes: Vec<Option<HeroMode>>,
    /// Flies (IsFlying), or has an air mode (HasAltMode with AltModeFlying).
    pub flies: bool,
}

#[derive(Clone, Debug, Serialize)]
pub struct SpellOption {
    pub name: String,
    pub housing: i64,
    #[serde(skip)]
    pub spec: SpellSpec,
}

/// A scouted building a spell may be aimed at.
#[derive(Clone, Debug, Serialize)]
pub struct Target {
    pub name: String,
    /// Centre, tiles.
    pub x: f64,
    pub y: f64,
    /// Hit points, hundredths.
    pub hp: i64,
    /// Its weapon reaches flying units, ground units; damage per second (hundredths) of its weapon.
    pub air: bool,
    pub ground: bool,
    pub dps: i64,
}

impl Target {
    /// Hits only flying units with a damaging weapon (an Air Defense).
    pub fn anti_air(&self) -> bool {
        self.air && !self.ground && self.dps > 0
    }
}

/// Which loadout the search works with.
#[derive(Clone, Debug)]
pub enum LoadoutChoice {
    /// Search the loadout: heroes, equipment, pets, modes, spells, siege, Clan Castle troops and spells.
    Search,
    /// Use this loadout; only how it is used is searched.
    Fixed(Loadout),
}

#[derive(Clone, Debug, Default)]
struct HeroVars {
    equipment: usize,
    pet: usize,
    mode: usize,
    trigger: usize,
    edge: usize,
    tick: usize,
    delay: usize,
    hp: usize,
    percent: usize,
    army_hp: usize,
}

#[derive(Clone, Debug, Default)]
struct SpellVars {
    kind: usize,
    target: usize,
    tick: usize,
    dx: usize,
    dy: usize,
}

/// Indices of a space's variables in a candidate.
#[derive(Clone, Debug, Default)]
struct Vars {
    hero_set: usize,
    heroes: Vec<HeroVars>,
    spells: Vec<SpellVars>,
    cc_spells: Vec<SpellVars>,
    siege: usize,
    siege_edge: usize,
    siege_tick: usize,
    siege_open: usize,
    cc_troops: Vec<usize>,
    cc_edge: usize,
    cc_tick: usize,
    anchor: usize,
    /// Per (troop type j, group g) at j * groups + g: edge offset, tick, share.
    troops: Vec<[usize; 3]>,
}

/// Everything the search may choose for one base.
pub struct Space {
    pub troops: Army,
    pub groups: usize,
    pub heroes: Vec<HeroOptions>,
    /// Options of the hero-set variable: indices into `heroes`.
    pub hero_sets: Vec<Vec<usize>>,
    pub spells: Vec<SpellOption>,
    /// Per camp spell slot, its options (None: leave the slot empty).
    pub spell_slots: Vec<Vec<Option<usize>>>,
    pub spell_housing: i64,
    pub cc_spell_slots: Vec<Vec<Option<usize>>>,
    pub cc_spell_housing: i64,
    pub sieges: Vec<Option<String>>,
    /// Per Clan Castle troop kind, its options (name, housing); unused when `cc_fixed` is set.
    pub cc_troop_slots: Vec<Vec<Option<(String, i64)>>>,
    pub cc_fixed: Option<BTreeMap<String, usize>>,
    pub cc_troop_housing: i64,
    pub targets: Vec<Target>,
    pub zone: DeployZone,
    /// Centre of the Town Hall in tiles (the map centre without one).
    pub town_hall: (f64, f64),
    /// Every troop type of the army flies.
    pub army_flies: bool,
    /// Problems with a fixed loadout, as Loadout::check reports them.
    pub problems: Vec<String>,
    vars: Vars,
    cat_sizes: Vec<usize>,
    cat_names: Vec<String>,
    genes: Vec<Gaussian>,
}

/// Index of the first `None` option, if the list has one.
fn none_index<T>(options: &[Option<T>]) -> Option<usize> {
    options.iter().position(Option::is_none)
}

/// Every k-combination of 0..n in lexicographic order.
pub fn combinations(n: usize, k: usize) -> Vec<Vec<usize>> {
    let mut out = Vec::new();
    let mut pick: Vec<usize> = (0..k).collect();
    if k > n {
        return out;
    }
    loop {
        out.push(pick.clone());
        let Some(i) = (0..k).rev().find(|&i| pick[i] != i + n - k) else { return out };
        pick[i] += 1;
        for j in i + 1..k {
            pick[j] = pick[j - 1] + 1;
        }
    }
}

/// Whether level 1 of an entry is open at this Town Hall (its gate column within the export's cap).
fn unlocked(data: &GameData, section: Section, name: &str, column: &str, cap: &str) -> bool {
    let first = data.row(section, name, Some(1));
    match (first, data.cap(cap)) {
        (Ok(r), Some(c)) => r.get(column).and_then(|v| v.as_i64()).is_none_or(|v| v <= c),
        (Ok(_), None) => true,
        _ => false,
    }
}

fn troop_row_flies(data: &GameData, name: &str) -> bool {
    data.unit(name, None).is_some_and(|r| r.flag("IsFlying"))
}

impl Space {
    /// The choices for attacking `scout` (the base as scouted) with `troops` split in `groups` drops per type.
    pub fn new(data: &GameData, scout: &Layout, troops: Army, groups: usize, loadout: &LoadoutChoice) -> Result<Space, String> {
        let caps = ArmyCaps::from_data(data);
        let battle = Battle::new(data, scout)?;
        let mut targets: Vec<Target> = battle
            .buildings
            .iter()
            .filter(|b| !b.spec.is_wall())
            .map(|b| {
                let (air, ground, dps) = b.spec.weapon.as_ref().map_or((false, false, 0), |w| {
                    (w.air, w.ground, w.damage * w.burst.max(1) * w.targets.max(1) as i64 * TICKS_PER_SECOND / w.interval.max(1))
                });
                Target { name: b.spec.name.clone(), x: b.center.x as f64 / TILE as f64, y: b.center.y as f64 / TILE as f64, hp: b.hp, air, ground, dps }
            })
            .collect();
        let mid = GRID as f64 / 2.0;
        if targets.is_empty() {
            targets.push(Target { name: "map centre".into(), x: mid, y: mid, hp: 0, air: false, ground: false, dps: 0 });
        }
        let town_hall = battle
            .buildings
            .iter()
            .find(|b| b.spec.class == "Town Hall")
            .map_or((mid, mid), |b| (b.center.x as f64 / TILE as f64, b.center.y as f64 / TILE as f64));
        let attack_spells: Vec<SpellOption> = data
            .names(Section::Spells)
            .into_iter()
            .filter_map(|name| {
                let row = data.attack_spell_row(&name)?;
                let mut spec = SpellSpec::from_row(row);
                spec.name = name.clone();
                Some(SpellOption { housing: row.int("HousingSpace").max(1), name, spec })
            })
            .collect();
        let army_flies = !troops.is_empty() && troops.iter().all(|(t, _)| troop_row_flies(data, t));
        let mut space = Space {
            troops,
            groups: groups.max(1),
            heroes: Vec::new(),
            hero_sets: Vec::new(),
            spells: attack_spells,
            spell_slots: Vec::new(),
            spell_housing: caps.spell_housing,
            cc_spell_slots: Vec::new(),
            cc_spell_housing: caps.cc_spell_housing,
            sieges: vec![None],
            cc_troop_slots: Vec::new(),
            cc_fixed: None,
            cc_troop_housing: caps.cc_troop_housing,
            targets,
            zone: DeployZone::new(data, scout).centred(),
            town_hall,
            army_flies,
            problems: Vec::new(),
            vars: Vars::default(),
            cat_sizes: Vec::new(),
            cat_names: Vec::new(),
            genes: Vec::new(),
        };
        match loadout {
            LoadoutChoice::Search => space.open_search(data, &caps),
            LoadoutChoice::Fixed(l) => space.open_fixed(data, l)?,
        }
        space.build_vars();
        Ok(space)
    }

    fn hero_flies(data: &GameData, name: &str) -> bool {
        data.row(Section::Heroes, name, None).is_ok_and(|r| r.flag("IsFlying") || (r.flag("HasAltMode") && r.flag("AltModeFlying")))
    }

    fn open_search(&mut self, data: &GameData, caps: &ArmyCaps) {
        let pets: Vec<Option<String>> = std::iter::once(None)
            .chain(
                data.names(Section::Pets)
                    .into_iter()
                    .filter(|p| unlocked(data, Section::Pets, p, "LaboratoryLevel", "Pet House"))
                    .filter(|p| !data.pet(p, None).is_some_and(|r| r.flag("IsSecondaryTroop")))
                    .map(Some),
            )
            .collect();
        let equipment = data.names(Section::Equipment);
        for name in data.names(Section::Heroes) {
            if !unlocked(data, Section::Heroes, &name, "RequiredHeroTavernLevel", "Hero Hall") {
                continue;
            }
            let row = data.row(Section::Heroes, &name, None).ok();
            let slots = row.map(|r| r.int("ItemSlotCount")).filter(|&n| n > 0).map_or(crate::rules::DEFAULT_EQUIPMENT_SLOTS, |n| n as usize);
            let legal: Vec<String> = equipment
                .iter()
                .filter(|e| unlocked(data, Section::Equipment, e, "RequiredBlacksmithLevel", "Blacksmith"))
                .filter(|e| data.equipment(e, None).is_some_and(|r| {
                    let spec = EquipmentSpec::from_row(e, r);
                    spec.allows(&name) && !spec.deprecated
                }))
                .cloned()
                .collect();
            let sets: Vec<Vec<String>> =
                combinations(legal.len(), slots.min(legal.len())).into_iter().map(|c| c.into_iter().map(|k| legal[k].clone()).collect()).collect();
            let modes = if row.is_some_and(|r| r.flag("HasAltMode")) { vec![Some(HeroMode::Ground), Some(HeroMode::Air)] } else { vec![None] };
            self.heroes.push(HeroOptions { flies: Self::hero_flies(data, &name), name, equipment: sets, pets: pets.clone(), modes });
        }
        self.hero_sets = combinations(self.heroes.len(), caps.hero_slots.min(self.heroes.len()));
        let slots = |housing: i64, spells: &[SpellOption]| -> Vec<Vec<Option<usize>>> {
            let fits: Vec<usize> = (0..spells.len()).filter(|&s| spells[s].housing <= housing).collect();
            let Some(least) = fits.iter().map(|&s| spells[s].housing).min() else { return Vec::new() };
            let n = ((housing / least.max(1)) as usize).min(MAX_SPELL_SLOTS);
            vec![std::iter::once(None).chain(fits.iter().map(|&s| Some(s))).collect(); n]
        };
        self.spell_slots = slots(caps.spell_housing, &self.spells);
        self.cc_spell_slots = slots(caps.cc_spell_housing, &self.spells);
        let troop_names = data.names(Section::Troops);
        let is_siege = |n: &str| data.row(Section::Troops, n, None).is_ok_and(|r| TroopSpec::is_siege_row(&r));
        self.sieges.extend(troop_names.iter().filter(|n| is_siege(n)).cloned().map(Some));
        let cc: Vec<Option<(String, i64)>> = std::iter::once(None)
            .chain(troop_names.iter().filter(|n| !is_siege(n)).filter_map(|n| {
                let housing = data.row(Section::Troops, n, None).ok()?.int("HousingSpace");
                (housing > 0 && housing <= caps.cc_troop_housing).then(|| Some((n.clone(), housing)))
            }))
            .collect();
        // Kinds fill what room the Clan Castle has, so they are offered only when the export states that room (an
        // export without an army block reads as unlimited housing: every kind would fill it with ~10^17 units).
        if cc.len() > 1 && data.army(&["clan_castle", "troops"]).is_some() {
            self.cc_troop_slots = vec![cc; CC_TROOP_KINDS];
        }
    }

    fn open_fixed(&mut self, data: &GameData, loadout: &Loadout) -> Result<(), String> {
        let (legal, problems) = loadout.check(data);
        self.problems = problems;
        for h in &legal.heroes {
            self.heroes.push(HeroOptions {
                name: h.name.clone(),
                equipment: vec![h.equipment.clone()],
                pets: vec![h.pet.clone()],
                modes: vec![h.mode],
                flies: Self::hero_flies(data, &h.name),
            });
        }
        self.hero_sets = vec![(0..self.heroes.len()).collect()];
        let expand = |spells: &BTreeMap<String, usize>, options: &[SpellOption]| -> Result<Vec<Vec<Option<usize>>>, String> {
            let mut slots = Vec::new();
            for (name, &n) in spells {
                let s = options.iter().position(|o| &o.name == name).ok_or(format!("spell {name} is not an attack spell of the export"))?;
                slots.extend(std::iter::repeat_n(vec![Some(s)], n));
            }
            Ok(slots)
        };
        self.spell_slots = expand(&legal.spells, &self.spells)?;
        self.cc_spell_slots = expand(&legal.cc_spells, &self.spells)?;
        self.spell_housing = self.spell_slots.iter().map(|o| self.spells[o[0].unwrap()].housing).sum();
        self.cc_spell_housing = self.cc_spell_slots.iter().map(|o| self.spells[o[0].unwrap()].housing).sum();
        self.sieges = vec![legal.siege.clone()];
        self.cc_fixed = Some(legal.cc_troops.clone());
        if !legal.troops.is_empty() {
            self.troops = legal.troops.iter().map(|(n, c)| (n.clone(), *c)).collect();
            self.army_flies = self.troops.iter().all(|(t, _)| troop_row_flies(data, t));
        }
        Ok(())
    }

    fn cat(&mut self, name: String, n: usize) -> usize {
        self.cat_sizes.push(n.max(1));
        self.cat_names.push(name);
        self.cat_sizes.len() - 1
    }

    fn real(&mut self, g: Gaussian) -> usize {
        self.genes.push(g);
        self.genes.len() - 1
    }

    fn build_vars(&mut self) {
        let anchor = Gaussian { period: EDGE_PERIOD, ..Gaussian::new("anchor edge", 2.0, 2.0, 0.02, f64::NEG_INFINITY, f64::INFINITY) };
        let mut v = Vars { anchor: self.real(anchor), ..Vars::default() };
        for (troop, _) in self.troops.clone() {
            for g in 0..self.groups {
                let spread = (g as f64 - (self.groups - 1) as f64 / 2.0) * 0.15;
                v.troops.push([
                    self.real(Gaussian::new(format!("{troop} group {g} edge offset"), spread, 0.3, 0.02, -2.0, 2.0)),
                    self.real(Gaussian::new(format!("{troop} group {g} tick"), 0.0, MAX_DROP_TICK / 4.0, 10.0, 0.0, MAX_DROP_TICK)),
                    self.real(Gaussian::new(format!("{troop} group {g} share"), 0.0, 1.0, 0.02, -20.0, 20.0)),
                ]);
            }
        }
        v.hero_set = self.cat("hero set".into(), self.hero_sets.len());
        for h in self.heroes.clone() {
            let n = &h.name;
            v.heroes.push(HeroVars {
                equipment: self.cat(format!("{n} equipment"), h.equipment.len()),
                pet: self.cat(format!("{n} pet"), h.pets.len()),
                mode: self.cat(format!("{n} mode"), h.modes.len()),
                trigger: self.cat(format!("{n} ability trigger"), TRIGGERS.len()),
                edge: self.real(Gaussian::new(format!("{n} edge offset"), 0.0, 0.3, 0.02, -2.0, 2.0)),
                tick: self.real(Gaussian::new(format!("{n} deploy tick"), 5.0 * SEC, 5.0 * SEC, 10.0, 0.0, MAX_HERO_TICK)),
                delay: self.real(Gaussian::new(format!("{n} ability delay"), 15.0 * SEC, 10.0 * SEC, 10.0, 0.0, MAX_ABILITY_DELAY)),
                hp: self.real(Gaussian::new(format!("{n} ability at hp below %"), 50.0, 20.0, 2.0, 5.0, 95.0)),
                percent: self.real(Gaussian::new(format!("{n} ability at destruction %"), 40.0, 20.0, 2.0, 1.0, 99.0)),
                army_hp: self.real(Gaussian::new(format!("{n} ability at army hp below %"), 75.0, 12.0, 2.0, 10.0, 99.0)),
            });
        }
        let spell_vars = |space: &mut Space, slots: usize, what: &str| -> Vec<SpellVars> {
            (0..slots)
                .map(|j| {
                    let n = if what == "spell" { space.spell_slots[j].len() } else { space.cc_spell_slots[j].len() };
                    let targets = space.targets.len();
                    SpellVars {
                        kind: space.cat(format!("{what} slot {j}"), n),
                        target: space.cat(format!("{what} slot {j} target"), targets),
                        tick: space.real(Gaussian::new(format!("{what} slot {j} tick"), 20.0 * SEC, 15.0 * SEC, 10.0, 0.0, MAX_CAST_TICK)),
                        dx: space.real(Gaussian::new(format!("{what} slot {j} dx"), 0.0, 1.0, 0.1, -MAX_SPELL_OFFSET, MAX_SPELL_OFFSET)),
                        dy: space.real(Gaussian::new(format!("{what} slot {j} dy"), 0.0, 1.0, 0.1, -MAX_SPELL_OFFSET, MAX_SPELL_OFFSET)),
                    }
                })
                .collect()
        };
        v.spells = spell_vars(self, self.spell_slots.len(), "spell");
        v.cc_spells = spell_vars(self, self.cc_spell_slots.len(), "clan castle spell");
        v.siege = self.cat("siege".into(), self.sieges.len());
        v.siege_edge = self.real(Gaussian::new("siege edge offset", 0.0, 0.3, 0.02, -2.0, 2.0));
        v.siege_tick = self.real(Gaussian::new("siege tick", 10.0 * SEC, 8.0 * SEC, 10.0, 0.0, MAX_HERO_TICK));
        v.siege_open = self.real(Gaussian::new("siege open delay", 20.0 * SEC, 15.0 * SEC, 10.0, 0.0, OPEN_NEVER_AFTER + 30.0 * SEC));
        v.cc_troops = (0..self.cc_troop_slots.len()).map(|k| self.cat(format!("clan castle troop kind {k}"), self.cc_troop_slots[k].len())).collect();
        v.cc_edge = self.real(Gaussian::new("clan castle edge offset", 0.0, 0.3, 0.02, -2.0, 2.0));
        v.cc_tick = self.real(Gaussian::new("clan castle tick", 15.0 * SEC, 10.0 * SEC, 10.0, 0.0, MAX_HERO_TICK));
        self.vars = v;
    }

    /// The initial search distribution: uniform categoricals, the genes' starting means and spreads.
    pub fn dist(&self) -> Dist {
        Dist { cats: self.cat_sizes.iter().map(|&n| Categorical::uniform(n)).collect(), reals: self.genes.clone() }
    }

    /// Names of the categorical variables, in candidate order.
    pub fn cat_names(&self) -> &[String] {
        &self.cat_names
    }

    /// A human label for option `k` of categorical variable `var`.
    pub fn option_label(&self, var: usize, k: usize) -> String {
        let v = &self.vars;
        let show = |o: &Option<String>| o.clone().unwrap_or_else(|| "none".into());
        if var == v.hero_set {
            return self.hero_sets[k].iter().map(|&h| self.heroes[h].name.clone()).collect::<Vec<_>>().join(" + ");
        }
        for (h, hv) in v.heroes.iter().enumerate() {
            let o = &self.heroes[h];
            if var == hv.equipment {
                return o.equipment[k].join(" + ");
            } else if var == hv.pet {
                return show(&o.pets[k]);
            } else if var == hv.mode {
                return o.modes[k].map_or("default".into(), |m| format!("{m:?}").to_lowercase());
            } else if var == hv.trigger {
                return format!("{:?}", TRIGGERS[k]);
            }
        }
        for (slots, vars) in [(&self.spell_slots, &v.spells), (&self.cc_spell_slots, &v.cc_spells)] {
            for (j, sv) in vars.iter().enumerate() {
                if var == sv.kind {
                    return slots[j][k].map_or("none".into(), |s| self.spells[s].name.clone());
                } else if var == sv.target {
                    let t = &self.targets[k];
                    return format!("{} at ({:.1}, {:.1})", t.name, t.x, t.y);
                }
            }
        }
        if var == v.siege {
            return show(&self.sieges[k]);
        }
        if let Some(slot) = v.cc_troops.iter().position(|&c| c == var) {
            return self.cc_troop_slots[slot][k].as_ref().map_or("none".into(), |(n, _)| n.clone());
        }
        k.to_string()
    }

    /// The plan a candidate stands for, and the variables it used.
    pub fn decode(&self, c: &Candidate) -> Decoded {
        let mut d = Use { c, cats: vec![None; c.cats.len()], reals: vec![None; c.reals.len()] };
        let v = &self.vars;
        let mut actions = Vec::new();
        let anchor = d.real(v.anchor);
        for (j, (troop, total)) in self.troops.iter().enumerate() {
            let genes = &v.troops[j * self.groups..(j + 1) * self.groups];
            let counts = split_counts(*total, &genes.iter().map(|g| d.real(g[2])).collect::<Vec<_>>());
            for (g, &count) in counts.iter().enumerate() {
                if count == 0 {
                    continue;
                }
                let (x, y) = self.zone.point(anchor + d.real(genes[g][0]));
                let tick = d.real(genes[g][1]).round() as i64;
                actions.push(Action::Deploy(Deploy { tick, troop: troop.clone(), level: None, count, x, y }));
            }
        }
        let mut heroes = Vec::new();
        let mut pets_taken: Vec<String> = Vec::new();
        for &h in &self.hero_sets[d.cat(v.hero_set)] {
            let (o, hv) = (&self.heroes[h], &v.heroes[h]);
            let equipment = o.equipment.get(d.cat(hv.equipment)).cloned().unwrap_or_default();
            let mut pet = o.pets[d.cat(hv.pet)].clone();
            if let Some(p) = pet.clone() {
                if pets_taken.contains(&p) {
                    pet = None;
                    d.set_cat(hv.pet, none_index(&o.pets));
                } else {
                    pets_taken.push(p);
                }
            }
            let mode = o.modes[d.cat(hv.mode)];
            heroes.push(HeroLoadout { name: o.name.clone(), level: None, equipment, pet, mode, ..HeroLoadout::default() });
            let (x, y) = self.zone.point(anchor + d.real(hv.edge));
            let tick = d.real(hv.tick).round() as i64;
            actions.push(Action::DeployHero { tick, hero: o.name.clone(), x, y });
            let hero = o.name.clone();
            actions.push(match TRIGGERS[d.cat(hv.trigger)] {
                Trigger::AfterDeploy => Action::Ability { hero, tick: Some(tick + d.real(hv.delay).round() as i64), when: None },
                Trigger::HpBelow => Action::Ability { hero, tick: Some(tick), when: Some(When::HpBelowPct(d.real(hv.hp).round() as i64)) },
                Trigger::PercentAtLeast => Action::Ability { hero, tick: Some(tick), when: Some(When::PercentAtLeast(d.real(hv.percent).round() as u32)) },
                Trigger::ArmyHpBelow => Action::Ability { hero, tick: Some(tick), when: Some(When::ArmyHpBelowPct(d.real(hv.army_hp).round() as i64)) },
            });
        }
        let spells = self.cast(&mut d, &self.spell_slots, &v.spells, self.spell_housing, SpellSource::Camp, &mut actions);
        let cc_spells = self.cast(&mut d, &self.cc_spell_slots, &v.cc_spells, self.cc_spell_housing, SpellSource::Cc, &mut actions);
        let siege = self.sieges[d.cat(v.siege)].clone();
        if siege.is_some() {
            let (x, y) = self.zone.point(anchor + d.real(v.siege_edge));
            let tick = d.real(v.siege_tick).round() as i64;
            actions.push(Action::DeploySiege { tick, x, y });
            let open = d.real(v.siege_open);
            if open <= OPEN_NEVER_AFTER {
                actions.push(Action::OpenSiege { tick: tick + open.round() as i64 });
            }
        }
        let cc_troops = match &self.cc_fixed {
            Some(fixed) => fixed.clone(),
            None => {
                let mut room = self.cc_troop_housing;
                let mut troops = BTreeMap::new();
                for (k, &var) in v.cc_troops.iter().enumerate() {
                    let options = &self.cc_troop_slots[k];
                    let Some((name, housing)) = options[d.cat(var)].clone() else { continue };
                    let n = room / housing;
                    if n == 0 {
                        d.set_cat(var, none_index(options));
                        continue;
                    }
                    room -= n * housing;
                    *troops.entry(name).or_insert(0) += n as usize;
                }
                troops
            }
        };
        if !cc_troops.is_empty() && siege.is_none() {
            let (x, y) = self.zone.point(anchor + d.real(v.cc_edge));
            actions.push(Action::DeployCc { tick: d.real(v.cc_tick).round() as i64, x, y });
        }
        // In time order (stable), as an SFT answer lists its actions: abilities waiting on a condition are checked
        // in list order, which decides who presses first when two conditions hold on the same tick, so the plan
        // scored is ordered as the answer is.
        actions.sort_by_key(Action::tick);
        let army = Loadout {
            heroes,
            spells,
            siege,
            cc_troops,
            cc_spells,
            troops: self.troops.iter().map(|(n, c)| (n.clone(), *c)).collect(),
        };
        Decoded { plan: Plan { deploys: Vec::new(), army: Some(army), actions, seed: None }, cats: d.cats, reals: d.reals }
    }

    /// Fill spell slots in order (a spell that no longer fits leaves its slot empty) and aim each cast; returns the
    /// spell counts for the loadout.
    fn cast(&self, d: &mut Use, slots: &[Vec<Option<usize>>], vars: &[SpellVars], housing: i64, source: SpellSource, actions: &mut Vec<Action>) -> BTreeMap<String, usize> {
        let mut room = housing;
        let mut counts = BTreeMap::new();
        for (j, sv) in vars.iter().enumerate() {
            let Some(s) = slots[j][d.cat(sv.kind)] else { continue };
            let spell = &self.spells[s];
            if spell.housing > room {
                d.set_cat(sv.kind, none_index(&slots[j]));
                continue;
            }
            room -= spell.housing;
            *counts.entry(spell.name.clone()).or_insert(0) += 1;
            let t = &self.targets[d.cat(sv.target)];
            let (x, y) = (cell_centre(t.x + d.real(sv.dx)), cell_centre(t.y + d.real(sv.dy)));
            actions.push(Action::Cast { tick: d.real(sv.tick).round() as i64, spell: spell.name.clone(), level: None, x, y, source });
        }
        counts
    }
}

/// Reads a candidate during decoding and records which variables the plan used.
struct Use<'a> {
    c: &'a Candidate,
    cats: Vec<Option<usize>>,
    reals: Vec<Option<f64>>,
}

impl Use<'_> {
    fn cat(&mut self, k: usize) -> usize {
        self.cats[k] = Some(self.c.cats[k]);
        self.c.cats[k]
    }

    /// Record what the plan did instead of the candidate's pick (None: the variable counts as unused).
    fn set_cat(&mut self, k: usize, value: Option<usize>) {
        self.cats[k] = value;
    }

    fn real(&mut self, k: usize) -> f64 {
        self.reals[k] = Some(self.c.reals[k]);
        self.c.reals[k]
    }
}

// ---- meta templates ----

/// Equipment a Town Hall 18 player would try on each hero with a Dragon army, best first; pieces the export lacks
/// are skipped, and a hero without hints takes its first legal set.
const EQUIPMENT_HINTS: &[(&str, &[&str])] = &[
    ("Grand Warden", &["Eternal Tome", "Life Gem", "Rage Gem", "Healing Tome"]),
    ("Dragon Duke", &["Fire Heart", "Flame Blower", "Stun Blaster", "Rocket Backpack"]),
    ("Minion Prince", &["Henchmen Puppet", "Dark Orb", "Metal Pants", "Dark Crown"]),
    ("Royal Champion", &["Seeking Shield", "Rocket Spear", "Electro Boots", "Frost Charm"]),
    ("Archer Queen", &["Invisibility Vial", "Frozen Arrow", "Healer Puppet", "Piercing Arrow"]),
    ("Barbarian King", &["Spiky Ball", "Earthquake Boots", "Giant Gauntlet", "Rage Vial"]),
];

/// Pets by hero, best first (each pet goes with one hero).
const PET_HINTS: &[(&str, &[&str])] = &[
    ("Grand Warden", &["Phoenix", "Electro Owl"]),
    ("Dragon Duke", &["Electro Owl", "Unicorn"]),
    ("Minion Prince", &["Angry Jelly", "Sneezy"]),
    ("Royal Champion", &["Spirit Fox", "Frosty"]),
    ("Archer Queen", &["Unicorn", "Frosty"]),
    ("Barbarian King", &["Mighty Yak", "LASSI"]),
];

/// Ground heroes to fill hero slots the flying heroes leave, best first.
const GROUND_HERO_HINTS: &[&str] = &["Royal Champion", "Archer Queen", "Barbarian King"];

/// Siege machines for an air army, then for a ground army.
const AIR_SIEGE_HINTS: &[&str] = &["Battle Blimp", "Stone Slammer"];
const GROUND_SIEGE_HINTS: &[&str] = &["Wall Wrecker", "Siege Barracks"];

fn hints<'a>(table: &'a [(&str, &'a [&'a str])], hero: &str) -> &'a [&'a str] {
    table.iter().find(|(h, _)| *h == hero).map_or(&[], |(_, v)| v)
}

/// What a spell does for a Dragon attack, read from its columns.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Role {
    /// One strike of direct damage (Lightning).
    Zap,
    /// A share of buildings' hit points (Earthquake).
    Quake,
    /// Damage boost for the attackers (Rage).
    Rage,
    /// Freezes what it lands on for a second or more, with no shield, invisibility or ability (Freeze).
    Freeze,
    /// Speed only (Haste).
    Haste,
    Other,
}

fn role(s: &SpellSpec) -> Role {
    if s.building_permil > 0 {
        Role::Quake
    } else if s.damage > 0 && s.hits <= 1 {
        Role::Zap
    } else if s.damage_boost_pct > 0 {
        Role::Rage
    } else if s.freeze >= ms_to_ticks(1000) && s.shield_pct == 0 && s.invisibility == 0 && s.give_ability.is_none() {
        Role::Freeze
    } else if s.speed_pct > 0 {
        Role::Haste
    } else {
        Role::Other
    }
}

/// Damage (hundredths) one zap or quake deals to a target of `hp` hundredths (rules::planned_spell_damage); other
/// spells count for nothing here.
fn spell_damage(s: &SpellSpec, hp: i64) -> i64 {
    match role(s) {
        Role::Zap | Role::Quake => crate::rules::planned_spell_damage(s, hp),
        _ => 0,
    }
}

impl Space {
    fn first_with(&self, r: Role) -> Option<usize> {
        (0..self.spells.len()).find(|&s| role(&self.spells[s].spec) == r)
    }

    /// Housing a template package may fill: `housing`, but no more than the slots hold when their count was capped
    /// at MAX_SPELL_SLOTS (an export without an army block reads as unlimited housing).
    fn room(&self, housing: i64, slots: &[Vec<Option<usize>>]) -> i64 {
        let least = slots.iter().flatten().flatten().map(|&s| self.spells[s].housing).min().unwrap_or(1);
        housing.min(MAX_SPELL_SLOTS as i64 * least)
    }

    /// Spell kinds for one package, within `housing`: names a TH18 player would recognise, and the kinds in cast
    /// order. Packages whose spells the export lacks are left out.
    fn packages(&self, housing: i64, ad_hp: i64) -> Vec<(&'static str, Vec<usize>)> {
        let (zap, quake, rage, freeze) = (self.first_with(Role::Zap), self.first_with(Role::Quake), self.first_with(Role::Rage), self.first_with(Role::Freeze));
        let h = |s: usize| self.spells[s].housing;
        let fill = |mut kinds: Vec<usize>, extras: &[Option<usize>]| -> Vec<usize> {
            let mut used: i64 = kinds.iter().map(|&s| h(s)).sum();
            for &e in extras.iter().flatten().cycle().take(64) {
                if used + h(e) <= housing {
                    used += h(e);
                    kinds.push(e);
                }
            }
            kinds
        };
        let mut out = Vec::new();
        if let Some(z) = zap {
            let per_ad = ((ad_hp + spell_damage(&self.spells[z].spec, ad_hp) - 1) / spell_damage(&self.spells[z].spec, ad_hp).max(1)).max(1) as usize;
            let keep = rage.map_or(0, h);
            let ads = ((housing - keep).max(0) / (per_ad as i64 * h(z))) as usize;
            if ads > 0 {
                out.push(("lightning on air defenses", fill(vec![z; ads * per_ad], &[rage, freeze, zap])));
            }
            if let Some(q) = quake {
                let left = (ad_hp - spell_damage(&self.spells[q].spec, ad_hp)).max(0);
                let zaps = ((left + spell_damage(&self.spells[z].spec, ad_hp) - 1) / spell_damage(&self.spells[z].spec, ad_hp).max(1)) as usize;
                let cost = h(q) + zaps as i64 * h(z);
                let ads = ((housing - keep).max(0) / cost.max(1)) as usize;
                if ads > 0 {
                    let one: Vec<usize> = std::iter::once(q).chain(std::iter::repeat_n(z, zaps)).collect();
                    out.push(("lightning and earthquake on air defenses", fill(one.repeat(ads), &[rage, freeze, zap])));
                }
            }
            let two = (2 * per_ad) as i64 * h(z);
            if two <= housing && (rage.is_some() || freeze.is_some()) {
                out.push(("two air defenses down, rage and freeze", fill(vec![z; 2 * per_ad], &[rage, freeze])));
            }
        }
        if let Some(r) = rage.filter(|&r| h(r) <= housing) {
            let rages = vec![r; ((housing / 2) / h(r)).max(1) as usize];
            out.push(("rage and freeze on the dragon path", fill(rages, &[freeze, Some(r)])));
        }
        out
    }

    /// Anti-air targets, nearest the deploy point first; without any, the other air-hitting buildings by damage.
    fn air_targets(&self, from: (f64, f64)) -> (Vec<usize>, Vec<usize>) {
        let dist = |k: usize| (self.targets[k].x - from.0).hypot(self.targets[k].y - from.1);
        let mut ads: Vec<usize> = (0..self.targets.len()).filter(|&k| self.targets[k].anti_air()).collect();
        ads.sort_by(|&a, &b| dist(a).total_cmp(&dist(b)).then(a.cmp(&b)));
        let mut threats: Vec<usize> = (0..self.targets.len()).filter(|&k| self.targets[k].air && !self.targets[k].anti_air() && self.targets[k].dps > 0).collect();
        threats.sort_by(|&a, &b| self.targets[b].dps.cmp(&self.targets[a].dps).then(dist(a).total_cmp(&dist(b))).then(a.cmp(&b)));
        (ads, threats)
    }

    /// The target nearest a point, and the offset from its centre to the point (within MAX_SPELL_OFFSET).
    fn aim(&self, p: (f64, f64)) -> (usize, f64, f64) {
        let k = (0..self.targets.len())
            .min_by(|&a, &b| {
                let da = (self.targets[a].x - p.0).hypot(self.targets[a].y - p.1);
                let db = (self.targets[b].x - p.0).hypot(self.targets[b].y - p.1);
                da.total_cmp(&db).then(a.cmp(&b))
            })
            .unwrap_or(0);
        let t = &self.targets[k];
        (k, (p.0 - t.x).clamp(-MAX_SPELL_OFFSET, MAX_SPELL_OFFSET), (p.1 - t.y).clamp(-MAX_SPELL_OFFSET, MAX_SPELL_OFFSET))
    }

    /// Aim every filled spell slot of a candidate by its spell's role: zaps and quakes kill air defenses nearest the
    /// deploy point in turn (a quake first, then zaps until the sums pass its hit points), rages and hastes go along
    /// the line from the deploy point to the Town Hall, freezes on the strongest other air-hitting buildings, the
    /// rest on the middle of that line.
    fn aim_spells(&self, c: &mut Candidate, from: (f64, f64)) {
        let v = &self.vars;
        let (ads, threats) = self.air_targets(from);
        let mut slots: Vec<(usize, &SpellVars)> = Vec::new();
        for (j, sv) in v.spells.iter().enumerate() {
            if let Some(s) = self.spell_slots[j][c.cats[sv.kind]] {
                slots.push((s, sv));
            }
        }
        for (j, sv) in v.cc_spells.iter().enumerate() {
            if let Some(s) = self.cc_spell_slots[j][c.cats[sv.kind]] {
                slots.push((s, sv));
            }
        }
        let path = |f: f64| (from.0 + f * (self.town_hall.0 - from.0), from.1 + f * (self.town_hall.1 - from.1));
        let set = |c: &mut Candidate, sv: &SpellVars, (k, dx, dy): (usize, f64, f64), tick: f64| {
            c.cats[sv.target] = k;
            c.reals[sv.tick] = tick;
            c.reals[sv.dx] = dx;
            c.reals[sv.dy] = dy;
        };
        let by = |r: Role| -> Vec<&(usize, &SpellVars)> { slots.iter().filter(|(s, _)| role(&self.spells[*s].spec) == r).collect() };
        let (zaps, quakes) = (by(Role::Zap), by(Role::Quake));
        let (mut zi, mut qi, mut cast) = (0, 0, 0.0);
        let mut strike_targets = ads.iter().chain(threats.iter());
        while zi < zaps.len() || qi < quakes.len() {
            let Some(&k) = strike_targets.next() else { break };
            let mut left = self.targets[k].hp;
            if qi < quakes.len() {
                left -= spell_damage(&self.spells[quakes[qi].0].spec, self.targets[k].hp);
                set(c, quakes[qi].1, (k, 0.0, 0.0), 0.5 * SEC + cast);
                (qi, cast) = (qi + 1, cast + 15.0);
            }
            while left > 0 && zi < zaps.len() {
                left -= spell_damage(&self.spells[zaps[zi].0].spec, self.targets[k].hp).max(1);
                set(c, zaps[zi].1, (k, 0.0, 0.0), 0.5 * SEC + cast);
                (zi, cast) = (zi + 1, cast + 15.0);
            }
        }
        let boosts: Vec<_> = slots.iter().filter(|(s, _)| matches!(role(&self.spells[*s].spec), Role::Rage | Role::Haste)).collect();
        for (i, (_, sv)) in boosts.iter().enumerate() {
            let f = 0.3 + 0.55 * i as f64 / boosts.len().max(2) as f64;
            set(c, sv, self.aim(path(f)), (8.0 + 9.0 * i as f64) * SEC);
        }
        let freezes = by(Role::Freeze);
        for (i, (_, sv)) in freezes.iter().enumerate() {
            let aim = threats.get(i).map_or_else(|| self.aim(path(0.6)), |&k| (k, 0.0, 0.0));
            set(c, sv, aim, (22.0 + 6.0 * i as f64) * SEC);
        }
        for (_, sv) in by(Role::Other) {
            set(c, sv, self.aim(path(0.5)), 30.0 * SEC);
        }
    }

    /// A hero set for an air army: heroes that fly first (in hint order, then export order), then ground heroes in
    /// hint order; with `skip` > 0 the first two ground heroes swap places.
    fn hero_set_for(&self, skip: usize) -> Option<usize> {
        let slots = self.hero_sets.iter().map(Vec::len).max().unwrap_or(0);
        let rank = |h: usize| {
            let name = &self.heroes[h].name;
            let hinted = EQUIPMENT_HINTS.iter().position(|(n, _)| n == name).unwrap_or(usize::MAX);
            (!self.heroes[h].flies, hinted, h)
        };
        let mut flyers: Vec<usize> = (0..self.heroes.len()).filter(|&h| self.heroes[h].flies).collect();
        flyers.sort_by_key(|&h| rank(h));
        let mut ground: Vec<usize> = (0..self.heroes.len()).filter(|&h| !self.heroes[h].flies).collect();
        ground.sort_by_key(|&h| (GROUND_HERO_HINTS.iter().position(|n| *n == self.heroes[h].name).unwrap_or(usize::MAX), h));
        if skip > 0 && ground.len() > 1 {
            ground.swap(0, 1);
        }
        let mut want: Vec<usize> = flyers.into_iter().chain(ground).take(slots).collect();
        want.sort_unstable();
        self.hero_sets.iter().position(|s| *s == want)
    }

    /// Meta templates: for each hero variant, spell package and side of the map, a full candidate. Heroes that fly
    /// lead (the Grand Warden in air mode when it has one); the hero carrying an equipment piece whose ability aura
    /// shields 100% (the Eternal Tome) presses it when the army's hit points fall below 75%, the others at half
    /// their own hit points; spells follow the package and are aimed by role (see aim_spells); a siege machine that
    /// flies with an air army carries the Clan Castle troops, which are the army's own troop and the troop that
    /// best fills what is left.
    pub fn templates(&self, data: &GameData) -> Vec<(String, Candidate)> {
        let base = self.dist().mode();
        let v = &self.vars;
        let ad_hp = self.targets.iter().filter(|t| t.anti_air()).map(|t| t.hp).max().unwrap_or(0);
        let mut packages = if self.spell_slots.iter().any(|o| o.len() > 1) {
            self.packages(self.room(self.spell_housing, &self.spell_slots), ad_hp)
        } else {
            vec![("loadout spells", Vec::new())]
        };
        // No package applies without a strike spell or a Rage that fits; the heroes, siege machine and Clan Castle
        // still make templates, with the spell slots left empty.
        if packages.is_empty() {
            packages.push(("no spells", Vec::new()));
        }
        let mut cc_package = Vec::new();
        let cc_room = self.room(self.cc_spell_housing, &self.cc_spell_slots);
        let cc_pick = [Role::Freeze, Role::Rage, Role::Zap].into_iter().find_map(|r| self.first_with(r).filter(|&s| self.spells[s].housing <= cc_room));
        if let (Some(s), true) = (cc_pick, self.cc_spell_slots.iter().any(|o| o.len() > 1)) {
            cc_package = vec![s; (cc_room / self.spells[s].housing) as usize];
        }
        let variants: Vec<usize> = {
            let mut sets: Vec<usize> = (0..2).filter_map(|skip| self.hero_set_for(skip)).collect();
            sets.dedup();
            sets
        };
        let mut out = Vec::new();
        for (vi, &set) in variants.iter().enumerate() {
            for (pi, (pname, kinds)) in packages.iter().enumerate() {
                if vi > 0 && pi > 0 {
                    continue;
                }
                for side in [3.5, 0.5, 1.5, 2.5] {
                    let mut c = base.clone();
                    c.reals[v.anchor] = side;
                    for (k, g) in v.troops.iter().enumerate() {
                        let g_in = k % self.groups;
                        c.reals[g[0]] = (g_in as f64 - (self.groups - 1) as f64 / 2.0) * 0.12;
                        c.reals[g[1]] = 0.0;
                        c.reals[g[2]] = 0.0;
                    }
                    c.cats[v.hero_set] = set;
                    self.template_heroes(data, &mut c, set);
                    for (j, sv) in v.spells.iter().enumerate() {
                        if self.spell_slots[j].len() > 1 {
                            let want = kinds.get(j).copied();
                            c.cats[sv.kind] = self.spell_slots[j].iter().position(|o| *o == want).unwrap_or(0);
                        }
                    }
                    for (j, sv) in v.cc_spells.iter().enumerate() {
                        if self.cc_spell_slots[j].len() > 1 {
                            let want = cc_package.get(j).copied();
                            c.cats[sv.kind] = self.cc_spell_slots[j].iter().position(|o| *o == want).unwrap_or(0);
                        }
                    }
                    let from = self.zone.point(side);
                    self.aim_spells(&mut c, from);
                    self.template_siege_and_cc(data, &mut c);
                    let heroes = self.hero_sets[set].iter().map(|&h| self.heroes[h].name.as_str()).collect::<Vec<_>>().join(", ");
                    out.push((format!("{pname}; {heroes}; side {side}"), c));
                }
            }
        }
        out
    }

    fn template_heroes(&self, data: &GameData, c: &mut Candidate, set: usize) {
        let v = &self.vars;
        let mut taken: Vec<String> = Vec::new();
        for &h in &self.hero_sets[set] {
            let (o, hv) = (&self.heroes[h], &v.heroes[h]);
            let want = hints(EQUIPMENT_HINTS, &o.name);
            let score = |set: &Vec<String>| -> usize { set.iter().map(|e| want.iter().position(|w| w == e).map_or(100, |p| p)).sum() };
            c.cats[hv.equipment] = (0..o.equipment.len()).min_by_key(|&k| (score(&o.equipment[k]), k)).unwrap_or(0);
            let pet = hints(PET_HINTS, &o.name)
                .iter()
                .find_map(|p| o.pets.iter().position(|q| q.as_deref() == Some(p)).filter(|_| !taken.iter().any(|t| t == p)))
                .or_else(|| {
                    o.pets.iter().position(|q| {
                        q.as_ref().is_some_and(|p| !taken.contains(p) && data.pet(p, None).is_some_and(|r| r.flag("IsFlying") == o.flies))
                    })
                })
                .unwrap_or(0);
            if let Some(p) = &o.pets[pet] {
                taken.push(p.clone());
            }
            c.cats[hv.pet] = pet;
            c.cats[hv.mode] = o.modes.iter().position(|m| *m == Some(if self.army_flies { HeroMode::Air } else { HeroMode::Ground })).unwrap_or(0);
            let shields = o.equipment[c.cats[hv.equipment]].iter().any(|e| shield_aura(data, e));
            c.reals[hv.edge] = 0.0;
            c.reals[hv.tick] = if o.flies { 3.0 * SEC } else { 2.0 * SEC };
            if shields {
                c.cats[hv.trigger] = TRIGGERS.iter().position(|t| *t == Trigger::ArmyHpBelow).unwrap();
                c.reals[hv.army_hp] = 75.0;
            } else {
                c.cats[hv.trigger] = TRIGGERS.iter().position(|t| *t == Trigger::HpBelow).unwrap();
                c.reals[hv.hp] = 50.0;
            }
        }
    }

    fn template_siege_and_cc(&self, data: &GameData, c: &mut Candidate) {
        let v = &self.vars;
        let flies = |n: &str| troop_row_flies(data, n);
        if self.sieges.len() > 1 {
            let hinted = if self.army_flies { AIR_SIEGE_HINTS } else { GROUND_SIEGE_HINTS };
            let pick = hinted
                .iter()
                .find_map(|h| self.sieges.iter().position(|s| s.as_deref() == Some(h)))
                .or_else(|| self.sieges.iter().position(|s| s.as_deref().is_some_and(|n| flies(n) == self.army_flies)))
                .unwrap_or(0);
            c.cats[v.siege] = pick;
        }
        c.reals[v.siege_edge] = 0.0;
        c.reals[v.siege_tick] = 2.0 * SEC;
        c.reals[v.siege_open] = OPEN_NEVER_AFTER + 10.0 * SEC;
        if self.cc_troop_slots.len() >= 2 {
            let options = &self.cc_troop_slots[0];
            let main = self.troops.first().and_then(|(t, _)| options.iter().position(|o| o.as_ref().is_some_and(|(n, _)| n == t)));
            if let Some(m) = main {
                c.cats[v.cc_troops[0]] = m;
                let (_, housing) = options[m].clone().unwrap();
                let left = self.cc_troop_housing % housing;
                let rest = (0..options.len())
                    .filter(|&k| options[k].as_ref().is_some_and(|(n, h)| *h <= left && flies(n) == self.army_flies))
                    .min_by_key(|&k| {
                        let h = options[k].as_ref().unwrap().1;
                        (left % h, -h, k)
                    })
                    .unwrap_or(0);
                c.cats[v.cc_troops[1]] = rest;
            }
        }
        c.reals[v.cc_edge] = 0.0;
        c.reals[v.cc_tick] = 4.0 * SEC;
    }
}

/// Whether an equipment piece's main ability carries an aura that shields 100% (the Eternal Tome), read from its
/// ability's AuraSpell and that spell's ShieldProtectionPercent.
fn shield_aura(data: &GameData, equipment: &str) -> bool {
    let Some(row) = data.equipment(equipment, None) else { return false };
    EquipmentSpec::from_row(equipment, row).main.iter().any(|(name, level)| {
        data.special_ability(name, Some(*level)).is_some_and(|a| {
            a.text("AuraSpell").is_some_and(|s| data.spell(s, a.int("AuraSpellLevel").max(1) as usize).is_some_and(|r| r.int("ShieldProtectionPercent") >= 100))
        })
    })
}

// ---- search ----

#[derive(Clone, Debug, Serialize)]
pub struct AttackConfig {
    pub population: usize,
    pub elite: usize,
    pub iterations: usize,
    pub seed: u64,
    pub threads: usize,
    /// Weight of the old distribution in a refit (0.3: 70% from the elites).
    pub keep: f64,
    /// Share of every categorical's probability spread uniformly after a refit.
    pub floor: f64,
    /// Seed the first population with the meta templates.
    pub templates: bool,
}

impl Default for AttackConfig {
    fn default() -> Self {
        AttackConfig { population: 48, elite: 8, iterations: 10, seed: 1, threads: 1, keep: 0.3, floor: 0.05, templates: true }
    }
}

/// A plan the search scored, with where it came from.
#[derive(Clone, Debug, Serialize)]
pub struct Scored {
    pub source: String,
    pub score: f64,
    pub candidate: Candidate,
    pub plan: Plan,
}

#[derive(Clone, Debug, Serialize)]
pub struct AttackSearch {
    pub best: Scored,
    /// The best meta template of the first population, if templates were used.
    pub best_template: Option<Scored>,
    /// Per iteration: best score and mean elite score.
    pub history: Vec<(f64, f64)>,
    pub dist: Dist,
    pub battles: usize,
}

/// Cross-entropy search over a space, scored on `bases` (prepared guesses at the full base, see plan::prepare), with
/// elitism: the best `elite` candidates found so far take part in every refit, and after the first population a
/// MUTANT_SHARE of each is mutants of the best so far, so the search improves on its incumbent (often a template)
/// instead of having to beat it with fresh samples. Scores are deterministic, so kept candidates are not rerun.
pub fn search_attack(data: &GameData, bases: &[Result<Battle, String>], space: &Space, cfg: &AttackConfig) -> AttackSearch {
    let mut dist = space.dist();
    let templates = if cfg.templates { space.templates(data) } else { Vec::new() };
    let decoded: Vec<Decoded> = templates.iter().map(|(_, c)| space.decode(c)).collect();
    dist.prior(&decoded.iter().collect::<Vec<_>>(), cfg.floor);
    let mut rng = Rng::new(cfg.seed);
    let (mut best_template, mut history, mut battles) = (None::<Scored>, Vec::new(), 0);
    // The best candidates so far, best first: (scored, decoded).
    let mut kept: Vec<(Scored, Decoded)> = Vec::new();
    let population = cfg.population.max(1);
    let elite_n = cfg.elite.clamp(1, population);
    for it in 0..cfg.iterations.max(1) {
        let mut pop: Vec<(String, Candidate)> = if it == 0 { templates.iter().take(population).cloned().collect() } else { Vec::new() };
        let seeded = pop.len();
        if let Some((top, _)) = kept.first() {
            let mutants = ((population as f64 * MUTANT_SHARE).round() as usize).min(population - pop.len());
            // A mutant's source names the template or iteration its line started from.
            let root = top.source.rsplit(", mutant of ").next().unwrap_or(&top.source).to_string();
            for _ in 0..mutants {
                pop.push((format!("iteration {it}, mutant of {root}"), dist.mutate(&top.candidate, &mut rng)));
            }
        }
        while pop.len() < population {
            pop.push((format!("iteration {it}"), dist.sample(&mut rng)));
        }
        let decoded: Vec<Decoded> = pop.iter().map(|(_, c)| space.decode(c)).collect();
        let plans: Vec<Plan> = decoded.iter().map(|d| d.plan.clone()).collect();
        let scores = evaluate_on(data, bases, &plans, cfg.threads);
        battles += plans.len() * bases.len();
        let mut order: Vec<usize> = (0..pop.len()).collect();
        order.sort_by(|&a, &b| scores[b].total_cmp(&scores[a]).then(a.cmp(&b)));
        let scored = |k: usize| Scored { source: pop[k].0.clone(), score: scores[k], candidate: pop[k].1.clone(), plan: plans[k].clone() };
        if let Some(&t) = order.iter().find(|&&k| k < seeded).filter(|_| it == 0) {
            best_template = Some(scored(t));
        }
        let mean = order.iter().take(elite_n).map(|&k| scores[k]).sum::<f64>() / elite_n.min(pop.len()) as f64;
        history.push((scores[order[0]], mean));
        // Merge this population's best into the kept ones; an older candidate wins a tie.
        kept.extend(order.iter().take(elite_n).map(|&k| (scored(k), decoded[k].clone())));
        kept.sort_by(|a, b| b.0.score.total_cmp(&a.0.score));
        kept.truncate(elite_n);
        let elite: Vec<&Decoded> = kept.iter().map(|(_, d)| d).collect();
        dist.refit(&elite, cfg.keep, cfg.floor);
    }
    let best = kept.into_iter().next().expect("at least one candidate").0;
    AttackSearch { best, best_template, history, dist, battles }
}
