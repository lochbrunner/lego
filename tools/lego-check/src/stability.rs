//! Force- & Torque-Weighted LEGO Structural Stability, Pin-Slop & Axial-Play Analyzer.
//!
//! Complements 6-DOF infinitesimal kinematic rigidity (`shake.rs`) with real-world static
//! mechanics in ABS plastic so small decorative trim is never nagged while high-force /
//! high-leverage / gear-meshing defects fail deterministically:
//!   1. `PIN_SEGMENT_UNDERFILLED` — 0.5L thin liftarm floating loose on a 1L pin segment.
//!   2. `AXLE_EXCESSIVE_PLAY`     — rotating shaft with excessive free axial slide between
//!      stationary round bearings and axle-gripping retainers (can un-mesh gears or rattle).
//!   3. `ZERO_FRICTION_SWIVEL` / `SINGLE_PIN_OVERLOAD` / `SINGLE_PIN_LOW_MARGIN` —
//!      mass×lever-arm weighted audit of EVERY single-pin cut-edge (including integral-pin
//!      couplers such as `15100`, `4274`, `3749`, `43093`, not only `2780`/`6558`).
//!   4. `STUD_THROAT_PEEL` & `COLINEAR_PIN_HINGE` — real stud-footprint peel safety factor
//!      (with hollow-jumper `15573` derating) and colinear multi-pin hinge-line pitching
//!      audit (filtering out axial-sliding `AxleFree` bearings so loose shafts never mask
//!      a colinear hinge axis).

use std::collections::{HashMap, HashSet, VecDeque};

use crate::joints::{
    is_loose_cargo_part, part_label, ConnectionAudit, ConstraintKind, Friction, Severity,
};
use crate::ldraw::{HoleKind, PlacedPart, PortDb};
use crate::math::{point_to_segment_radial_and_t, segments_coaxial_overlap, to_world, Vec3};

const LDU_TO_M: f64 = 0.0004; // 1 LDU = 0.4 mm = 0.0004 m
const GRAVITY: f64 = 9.81; // m/s^2
const FRICTION_PIN_TORQUE_NM: f64 = 0.045; // Empirical static swivel torque of 1 LEGO 2780/6558/15100 pin
const NORMAL_STUD_FORCE_N: f64 = 2.0; // Empirical peel/pull force per standard ABS stud
const HOLLOW_JUMPER_FORCE_N: f64 = 1.2; // Hollow-center 15573 / 3794b jumper clutch derating
const SINGLE_STUD_SELF_ARM_M: f64 = 0.004; // ~10 LDU (4 mm) peel fulcrum radius of an isolated stud

#[derive(Clone, Debug)]
pub struct StabilityFinding {
    pub severity: Severity,
    pub code: &'static str,
    #[allow(dead_code)]
    pub part_idx: Option<usize>,
    pub safety_factor: Option<f64>,
    pub message: String,
}

#[derive(Clone, Debug)]
pub struct StabilityReport {
    #[allow(dead_code)]
    pub model_name: String,
    pub part_count: usize,
    pub total_mass_g: f64,
    pub findings: Vec<StabilityFinding>,
}

impl StabilityReport {
    pub fn errors(&self) -> Vec<&StabilityFinding> {
        self.findings
            .iter()
            .filter(|f| f.severity == Severity::Error)
            .collect()
    }

    pub fn warnings(&self) -> Vec<&StabilityFinding> {
        self.findings
            .iter()
            .filter(|f| f.severity == Severity::Warn)
            .collect()
    }
}

/// Empirical real-world LEGO ABS part mass estimate in grams (100% model-agnostic).
pub fn estimate_part_mass_g(part: &str, db: &PortDb) -> f64 {
    match part {
        // Large & medium rubber tires + rims
        "61480" | "54120" => 44.0,
        "15038" => 18.0,
        "32019" | "55976" => 16.0,
        "56145" | "86652" | "55981" => 8.5,
        "61254" | "42610" => 4.0,
        // Heavy Technic frames & long liftarms
        "64179" => 4.6,
        "32278" => 3.8,
        "32525" => 3.0,
        "40490" => 2.5,
        "32524" => 2.0,
        "32316" | "32526" | "32140" => 1.5,
        "32523" | "32017" | "6632" => 0.85,
        "60483" | "32013" | "32016" | "32039" | "15100" | "22961" | "6536" => 0.65,
        // Technic bricks
        "3895" => 4.2,
        "3701" => 1.6,
        "3700" => 0.9,
        "6541" => 0.5,
        "3709" => 0.95,
        // Gears, differentials, hubs
        "62821" => 3.8,
        "3648b" | "3648" => 1.8,
        "32269" | "94925" | "4185" | "2819" => 1.3,
        "32270" | "6589" | "4716" | "57585" | "61903" | "31794" => 0.9,
        "62520" | "62519" | "2736" => 0.45,
        // Engine parts
        "2850b" => 2.1,
        "2851" | "2852" | "2853a" | "2854" => 0.7,
        // Pins, bushes & axles
        "2780" | "3673" | "4274" | "89678" | "3749" | "43093" | "32123b" | "18654" => 0.18,
        "6558" | "32556" | "3713" | "32062" | "4519" => 0.30,
        "3705" | "32073" | "3706" => 0.55,
        "44294" | "3707" | "60485" | "3737" => 1.0,
        "59443" | "62462" | "6538c" => 0.55,
        // Large System plates & bricks
        "3032" => 3.6,
        "3034" | "3035" => 2.8,
        "3795" | "4477" => 2.1,
        "3020" | "3460" | "3009" | "3008" | "3001" => 1.8,
        "3021" | "3010" | "3004" | "3003" | "3710" => 1.1,
        "3022" | "3623" | "3023" | "15573" | "3937" | "3938" | "2540" | "60478" | "3941" => 0.65,
        "15068" | "11477" | "24201" | "63864" | "2431" | "3068b" | "87087" => 0.70,
        "3024" | "3005" | "3062b" | "3070b" | "61252" | "15712" | "11090" | "49668" => 0.30,
        "6141" | "85861" | "2412b" | "3957b" | "4599b" => 0.18,
        _ => {
            // Geometry-based fallback from stud/hole port counts in PortDb
            let (studs, holes) = db.get_part_ports(part);
            let n_ports = studs.len().max(holes.len());
            if n_ports == 0 {
                0.8
            } else {
                (0.25 * n_ports as f64).clamp(0.25, 6.0)
            }
        }
    }
}

fn branch_actuation_force_n(branch: &[usize], parts: &[PlacedPart]) -> f64 {
    let mut f: f64 = 0.0;
    for &i in branch {
        let p = &parts[i];
        let lo = p.comment.to_ascii_lowercase();
        let sub = p.submodel.as_str();
        if sub.contains("mower")
            || lo.contains("mower")
            || lo.contains("mähbalken")
            || lo.contains("clutch")
            || lo.contains("digging share")
            || lo.contains("steering")
            || lo.contains("bonnet")
            || lo.contains("hood")
        {
            f = f.max(0.85);
        } else if lo.contains("fender")
            || lo.contains("seat")
            || lo.contains("catch screen")
            || lo.contains("drawbar")
            || lo.contains("tipping")
        {
            f = f.max(0.55);
        }
    }
    if f == 0.0 && branch.len() >= 18 {
        f = 0.35; // gentle handling bump for any large exterior sub-assembly
    }
    f
}

fn is_hollow_jumper(part: &str) -> bool {
    matches!(part, "15573" | "3794b" | "3794a" | "3794")
}

fn is_rot_spinner_part(part: &str, db: &PortDb) -> bool {
    db.tire_parts.contains(part)
        || db.rim_parts.contains(part)
        || db.gear_specs.contains_key(part)
        || matches!(part, "4185" | "2819" | "32072")
}

/// Run all 4 force/torque-weighted structural stability, pin-slop, and axial-play checks.
pub fn run_stability_audit(
    parts: &[PlacedPart],
    audit: &ConnectionAudit,
    db: &PortDb,
    declared_mobile: Option<&HashSet<String>>,
) -> StabilityReport {
    let n = parts.len();
    let masses_g: Vec<f64> = parts.iter().map(|p| estimate_part_mass_g(&p.part, db)).collect();
    let total_mass_g: f64 = masses_g.iter().sum();
    let mut findings: Vec<StabilityFinding> = Vec::new();

    // Extract world holes once for checks 1 & 2
    struct WH {
        part_idx: usize,
        p0: Vec3,
        p1: Vec3,
        kind: HoleKind,
    }
    let mut world_holes: Vec<WH> = Vec::with_capacity(n * 4);
    for p in parts {
        let (_, holes) = db.get_part_ports(&p.part);
        for h in holes {
            world_holes.push(WH {
                part_idx: p.idx,
                p0: to_world(p.pos, p.rot, h.p0),
                p1: to_world(p.pos, p.rot, h.p1),
                kind: h.kind,
            });
        }
    }

    // -------------------------------------------------------------------------
    // CHECK 1: PIN_SEGMENT_UNDERFILLED (0.5L thin liftarm floating on 1L pin!)
    // -------------------------------------------------------------------------
    for p in parts {
        let Some(segs) = db.pin_segments.get(&p.part) else {
            continue;
        };
        for seg in segs {
            let seg_len = 2.0 * seg.half_len;
            if seg_len < 15.0 {
                continue;
            }
            let wc = to_world(p.pos, p.rot, seg.center);
            let wax = p.rot.mul_vec(seg.axis).norm();
            let wp0 = wc.add(wax.scale(-seg.half_len));
            let wp1 = wc.add(wax.scale(seg.half_len));
            let mut covs: Vec<(f64, f64)> = Vec::new();
            let mut hit_parts: Vec<usize> = Vec::new();
            for wh in &world_holes {
                if wh.part_idx == p.idx || wh.kind != HoleKind::Pin {
                    continue;
                }
                let (ok, _rad, ov) = segments_coaxial_overlap(wp0, wp1, wh.p0, wh.p1, 2.0, 0.98);
                if ok && ov >= 4.0 {
                    let (_, t0, _) = point_to_segment_radial_and_t(wh.p0, wp0, wp1);
                    let (_, t1, _) = point_to_segment_radial_and_t(wh.p1, wp0, wp1);
                    let lo = t0.min(t1).max(0.0);
                    let hi = t0.max(t1).min(seg_len);
                    if hi > lo {
                        covs.push((lo, hi));
                        hit_parts.push(wh.part_idx);
                    }
                }
            }
            if covs.is_empty() {
                continue;
            }
            covs.sort_by(|a, b| a.0.total_cmp(&b.0));
            let mut merged_cov = 0.0;
            let mut cur_lo = covs[0].0;
            let mut cur_hi = covs[0].1;
            for &(lo, hi) in covs.iter().skip(1) {
                if lo <= cur_hi + 0.25 {
                    cur_hi = cur_hi.max(hi);
                } else {
                    merged_cov += cur_hi - cur_lo;
                    cur_lo = lo;
                    cur_hi = hi;
                }
            }
            merged_cov += cur_hi - cur_lo;

            if merged_cov < 12.5 {
                hit_parts.sort_unstable();
                hit_parts.dedup();
                let mates = hit_parts
                    .iter()
                    .map(|&i| format!("{}:{}({})", parts[i].submodel, parts[i].part, parts[i].comment))
                    .collect::<Vec<_>>()
                    .join(", ");
                findings.push(StabilityFinding {
                    severity: Severity::Error,
                    code: "PIN_SEGMENT_UNDERFILLED",
                    part_idx: Some(p.idx),
                    safety_factor: Some(0.0),
                    message: format!(
                        "1L pin segment '{}' of {} is only {:.1}/{:.1} LDU filled by [{}] — thin part will slide loose along pin!",
                        seg.label,
                        part_label(p),
                        merged_cov,
                        seg_len,
                        mates
                    ),
                });
            }
        }
    }

    // -------------------------------------------------------------------------
    // CHECK 2: AXLE_EXCESSIVE_PLAY (coupled-shaft bearing-to-retainer slop!)
    // -------------------------------------------------------------------------
    // Build structural degree + gear-mesh presence per part
    let mut struct_nbrs: Vec<HashSet<usize>> = vec![HashSet::new(); n];
    let mut has_gear_mesh = vec![false; n];
    let mut engine_adj: Vec<Vec<usize>> = vec![Vec::new(); n];
    for e in &audit.edges {
        if e.kind == "GEAR_MESH" {
            has_gear_mesh[e.a] = true;
            has_gear_mesh[e.b] = true;
        }
        if e.structural {
            struct_nbrs[e.a].insert(e.b);
            struct_nbrs[e.b].insert(e.a);
        }
        if e.kind == "ENGINE" {
            engine_adj[e.a].push(e.b);
            engine_adj[e.b].push(e.a);
        }
    }

    struct AxleInfo {
        part_idx: usize,
        wp0: Vec3,
        dir: Vec3,
        mates: Vec<(usize, HoleKind, Vec3, Vec3)>,
    }
    let mut axles: Vec<AxleInfo> = Vec::new();
    let mut axle_idx_by_part: HashMap<usize, usize> = HashMap::new();
    for p in parts {
        let Some(aseg) = db.axle_segments.get(&p.part) else {
            continue;
        };
        let lo_c = p.comment.to_ascii_lowercase();
        if matches!(p.part.as_str(), "2736" | "3749" | "43093" | "22961")
            || lo_c.contains("piston rod")
            || lo_c.contains("telescop")
            || lo_c.contains("sliding ram")
            || lo_c.contains("cardan")
        {
            continue;
        }
        let wp0 = to_world(p.pos, p.rot, aseg.p0);
        let wp1 = to_world(p.pos, p.rot, aseg.p1);
        let dir = wp1.sub(wp0).norm();
        let mut mates = Vec::new();
        for wh in &world_holes {
            if wh.part_idx == p.idx {
                continue;
            }
            let (ok, _rad, ov) = segments_coaxial_overlap(wp0, wp1, wh.p0, wh.p1, 2.0, 0.98);
            if ok && ov >= 3.5 {
                mates.push((wh.part_idx, wh.kind, wh.p0, wh.p1));
            }
        }
        // Also capture 61903 U-joint grips along this axle
        for e in &audit.edges {
            if e.kind == "UJOINT" && (e.a == p.idx || e.b == p.idx) {
                let other = if e.a == p.idx { e.b } else { e.a };
                if parts[other].part == "61903" || parts[other].part == "62520" {
                    let c = parts[other].pos;
                    mates.push((other, HoleKind::Axle, c.add(dir.scale(-10.0)), c.add(dir.scale(10.0))));
                }
            }
        }
        axle_idx_by_part.insert(p.idx, axles.len());
        axles.push(AxleInfo {
            part_idx: p.idx,
            wp0,
            dir,
            mates,
        });
    }

    // Group coaxial rigidly-coupled shafts (sharing a coaxial AxleGrip coupler or ENGINE crank chain)
    let na = axles.len();
    let mut a_par: Vec<usize> = (0..na).collect();
    fn uf_find(par: &mut [usize], mut x: usize) -> usize {
        while par[x] != x {
            par[x] = par[par[x]];
            x = par[x];
        }
        x
    }
    let mut grip_owners: HashMap<usize, Vec<usize>> = HashMap::new();
    for (ai, ax) in axles.iter().enumerate() {
        for &(m_idx, hk, _, _) in &ax.mates {
            if hk == HoleKind::Axle {
                grip_owners.entry(m_idx).or_default().push(ai);
            }
        }
    }
    let try_couple = |a1: usize, a2: usize, axles: &[AxleInfo], par: &mut [usize]| {
        let d1 = axles[a1].dir;
        let d2 = axles[a2].dir;
        if d1.dot(d2).abs() < 0.98 {
            return;
        }
        let dv = axles[a2].wp0.sub(axles[a1].wp0);
        let along = dv.dot(d1);
        let rad = (dv.len_sq() - along * along).max(0.0).sqrt();
        if rad <= 3.5 {
            let r1 = uf_find(par, a1);
            let r2 = uf_find(par, a2);
            if r1 != r2 {
                par[r1] = r2;
            }
        }
    };
    for owners in grip_owners.values() {
        for i in 0..owners.len() {
            for j in (i + 1)..owners.len() {
                try_couple(owners[i], owners[j], &axles, &mut a_par);
            }
        }
    }
    // Also couple coaxial crankshaft segments connected through 2853a/2854 ENGINE crank couplers
    for ai in 0..na {
        let mut q = VecDeque::new();
        let mut vis: HashSet<usize> = HashSet::new();
        for &(m_idx, hk, _, _) in &axles[ai].mates {
            if hk == HoleKind::Axle && matches!(parts[m_idx].part.as_str(), "2853a" | "2854") {
                if vis.insert(m_idx) {
                    q.push_back(m_idx);
                }
            }
        }
        while let Some(u) = q.pop_front() {
            if let Some(owners) = grip_owners.get(&u) {
                for &aj in owners {
                    if aj != ai {
                        try_couple(ai, aj, &axles, &mut a_par);
                    }
                }
            }
            for &v in &engine_adj[u] {
                if matches!(parts[v].part.as_str(), "2853a" | "2854") && vis.insert(v) {
                    q.push_back(v);
                }
            }
        }
    }

    let mut shaft_groups: HashMap<usize, Vec<usize>> = HashMap::new();
    for ai in 0..na {
        let r = uf_find(&mut a_par, ai);
        shaft_groups.entry(r).or_default().push(ai);
    }

    for (_, grp) in shaft_groups {
        let origin = axles[grp[0]].wp0;
        let axis = axles[grp[0]].dir;
        let shaft_part_set: HashSet<usize> = grp.iter().map(|&ai| axles[ai].part_idx).collect();

        let mut bearings: Vec<(f64, f64, usize)> = Vec::new();
        let mut retainers: Vec<(f64, f64, usize)> = Vec::new();
        let mut geared = false;

        for &ai in &grp {
            let ax = &axles[ai];
            for &(m_idx, hk, mp0, mp1) in &ax.mates {
                let t0 = mp0.sub(origin).dot(axis);
                let t1 = mp1.sub(origin).dot(axis);
                let lo = t0.min(t1);
                let hi = t0.max(t1);
                match hk {
                    HoleKind::Axle => {
                        if has_gear_mesh[m_idx] {
                            geared = true;
                        }
                        retainers.push((lo, hi, m_idx));
                    }
                    HoleKind::Pin => {
                        // Only treat as a stationary bearing stop if it connects to something OTHER than just this shaft!
                        let anchored = struct_nbrs[m_idx]
                            .iter()
                            .any(|nb| !shaft_part_set.contains(nb));
                        if anchored {
                            bearings.push((lo, hi, m_idx));
                        }
                    }
                }
            }
        }
        if bearings.is_empty() || retainers.is_empty() {
            continue;
        }
        let mut shift_plus = f64::INFINITY;
        let mut shift_minus = f64::INFINITY;
        for &(b0, b1, _) in &bearings {
            let bc = 0.5 * (b0 + b1);
            for &(r0, r1, _) in &retainers {
                let rc = 0.5 * (r0 + r1);
                if rc < bc - 1.0 {
                    shift_plus = shift_plus.min((b0 - r1).max(0.0));
                } else if rc > bc + 1.0 {
                    shift_minus = shift_minus.min((r0 - b1).max(0.0));
                }
            }
        }
        if !shift_plus.is_finite() || !shift_minus.is_finite() {
            continue; // Already caught by AXLE_NO_RETENTION / AXLE_ONE_SIDED_SLIP in joints.rs
        }
        let total_play = shift_plus + shift_minus;
        let max_dir = shift_plus.max(shift_minus);
        let severity = if geared && (total_play >= 9.5 || max_dir >= 6.5) {
            Some(Severity::Error)
        } else if !geared && total_play >= 14.0 {
            Some(Severity::Error)
        } else if total_play >= 9.5 {
            Some(Severity::Warn)
        } else {
            None
        };
        if let Some(sev) = severity {
            let primary = axles[grp[0]].part_idx;
            let b_desc: Vec<String> = bearings
                .iter()
                .take(3)
                .map(|&(b0, b1, mi)| format!("{}[{:.0}..{:.0}]", parts[mi].part, b0, b1))
                .collect();
            let r_desc: Vec<String> = retainers
                .iter()
                .take(4)
                .map(|&(r0, r1, mi)| format!("{}[{:.0}..{:.0}]", parts[mi].part, r0, r1))
                .collect();
            let tag = if geared { "geared shaft" } else { "shaft" };
            findings.push(StabilityFinding {
                severity: sev,
                code: "AXLE_EXCESSIVE_PLAY",
                part_idx: Some(primary),
                safety_factor: Some((4.0 / total_play.max(0.1)).min(1.0)),
                message: format!(
                    "Excessive axial play {:.1} LDU (+{:.1}/-{:.1}) on {} {} | bearings=[{}] retainers=[{}] — add bush/half-bush to stop axial rattle/un-meshing!",
                    total_play,
                    shift_plus,
                    shift_minus,
                    tag,
                    part_label(&parts[primary]),
                    b_desc.join(", "),
                    r_desc.join(", ")
                ),
            });
        }
    }

    // -------------------------------------------------------------------------
    // BUILD STRUCTURAL MAIN COMPONENT (excluding GEAR_MESH & loose gravity cargo)
    // -------------------------------------------------------------------------
    let Some(main_comp) = audit.islands.first() else {
        return StabilityReport {
            model_name: audit.model_name.clone(),
            part_count: n,
            total_mass_g,
            findings,
        };
    };
    let in_main: HashSet<usize> = main_comp.iter().copied().collect();

    let mut adj_all: Vec<Vec<(usize, usize)>> = vec![Vec::new(); n]; // (neighbor, edge_idx)
    for (ei, e) in audit.edges.iter().enumerate() {
        if !e.structural || !in_main.contains(&e.a) || !in_main.contains(&e.b) {
            continue;
        }
        adj_all[e.a].push((e.b, ei));
        adj_all[e.b].push((e.a, ei));
    }

    // Build pin constraint lookup for pairs (min(a,b), max(a,b)) -> (pos, axis, friction)
    let mut pin_c_map: HashMap<(usize, usize), (Vec3, Vec3, Friction)> = HashMap::new();
    for c in &audit.constraints {
        if let ConstraintKind::Pin { pos, axis, friction } = c.kind {
            let k = (c.a.min(c.b), c.a.max(c.b));
            pin_c_map.entry(k).or_insert((pos, axis, friction));
        }
    }

    let is_declared_mobile_sub = |sub: &str| -> bool {
        declared_mobile
            .map(|set| set.contains(sub))
            .unwrap_or(false)
    };

    // -------------------------------------------------------------------------
    // CHECK 3: FORCE/TORQUE-WEIGHTED SINGLE-PIN CUT-EDGE AUDIT
    //          (Catches ALL pins: 2780, 6558, 15100, 4274, 3749, 43093, 3673, 32556!)
    // -------------------------------------------------------------------------
    let mut seen_pin_cut: HashSet<(usize, usize)> = HashSet::new();
    for (_ei, e) in audit.edges.iter().enumerate() {
        if e.kind != "PIN" || !e.structural || !in_main.contains(&e.a) || !in_main.contains(&e.b) {
            continue;
        }
        let pair_key = (e.a.min(e.b), e.a.max(e.b));
        if !seen_pin_cut.insert(pair_key) {
            continue;
        }
        // Check if removing ALL edges between e.a and e.b disconnects the structural graph
        let mut vis = HashSet::from([e.a]);
        let mut q = VecDeque::from([e.a]);
        let mut reached = false;
        while let Some(u) = q.pop_front() {
            for &(v, _) in &adj_all[u] {
                if (u == e.a && v == e.b) || (u == e.b && v == e.a) {
                    continue;
                }
                if v == e.b {
                    reached = true;
                    break;
                }
                if vis.insert(v) {
                    q.push_back(v);
                }
            }
            if reached {
                break;
            }
        }
        if reached {
            continue;
        }

        // Split into smaller detached branch `small` and larger grounded side
        let side_a: Vec<usize> = vis.iter().copied().collect();
        let side_b: Vec<usize> = main_comp
            .iter()
            .copied()
            .filter(|x| !vis.contains(x))
            .collect();
        let (small, anchor_node, detached_node) = if side_a.len() <= side_b.len() {
            (side_a, e.b, e.a)
        } else {
            (side_b, e.a, e.b)
        };

        if small.len() < 3 {
            continue;
        }
        // Skip loose cargo branches
        if small.iter().all(|&i| is_loose_cargo_part(&parts[i])) {
            continue;
        }
        // Deduplicate a 2-sided standalone pin (beamA -- pin -- beamB) by reporting ONLY the beam-attached side
        let is_pure_pin = |pid: &str| matches!(pid, "2780" | "3673" | "6558" | "32556" | "89678");
        if is_pure_pin(&parts[detached_node].part) {
            continue;
        }

        // Skip intentional cross-submodel kinematic hinges declared in rig.json
        let sub_anc = parts[anchor_node].submodel.as_str();
        let sub_det = parts[detached_node].submodel.as_str();
        if sub_anc != sub_det && is_declared_mobile_sub(sub_det) {
            continue;
        }
        if is_pure_pin(&parts[anchor_node].part) {
            let grounded_subs: HashSet<&str> = adj_all[anchor_node]
                .iter()
                .map(|&(nb, _)| parts[nb].submodel.as_str())
                .filter(|&s| s != sub_det)
                .collect();
            if !grounded_subs.is_empty() && is_declared_mobile_sub(sub_det) {
                continue;
            }
        }
        // Skip intentional wheel/gear/pulley spinners mounted on 3749/3673/43093
        if small.len() <= 4 && small.iter().any(|&i| is_rot_spinner_part(&parts[i].part, db)) {
            continue;
        }
        // Skip intentional 2-4 pc manual latch levers (comment contains "latch" or "handle" or "crank")
        if small.len() <= 4
            && small.iter().any(|&i| {
                let c = parts[i].comment.to_ascii_lowercase();
                c.contains("latch") || c.contains("crank") || c.contains("jack")
            })
        {
            continue;
        }
        // Skip intentional articulating tow-pin couplings for towed ground-wheeled trailers/implements:
        // when the detached branch rests on >= 2 tires of its own (ground-supported, not cantilevered in mid-air)
        // AND the cut pin itself is explicitly tagged as a tow/hitch coupling pin.
        let branch_tires = small
            .iter()
            .filter(|&&i| db.tire_parts.contains(&parts[i].part))
            .count();
        if branch_tires >= 2 {
            let ca = parts[anchor_node].comment.to_ascii_lowercase();
            let cd = parts[detached_node].comment.to_ascii_lowercase();
            let is_tow_coupling = ca.contains("tow pin")
                || cd.contains("tow pin")
                || ca.contains("hitch pin")
                || cd.contains("hitch pin")
                || ca.contains("hitch axle-pin")
                || cd.contains("hitch axle-pin");
            if is_tow_coupling {
                continue;
            }
        }

        let Some(&(pin_pos, pin_ax, friction)) = pin_c_map.get(&pair_key) else {
            continue;
        };

        // Compute branch mass, center of mass, outer reach perpendicular to pin axis, and mobile-child reach
        let mut mass_g = 0.0;
        let mut com = Vec3::ZERO;
        let mut r_max_perp = 0.0_f64;
        for &i in &small {
            let m = masses_g[i];
            mass_g += m;
            com = com.add(parts[i].pos.scale(m));
            let ri = parts[i].pos.sub(pin_pos);
            let rp = ri.sub(pin_ax.scale(ri.dot(pin_ax))).len();
            if rp > r_max_perp {
                r_max_perp = rp;
            }
        }
        if mass_g <= 1e-6 {
            continue;
        }
        com = com.scale(1.0 / mass_g);
        let mass_kg = mass_g * 0.001;
        let r = com.sub(pin_pos);
        let r_perp = r.sub(pin_ax.scale(r.dot(pin_ax)));
        let r_perp_ldu = r_perp.len();
        // If this rigid single-pin mount carries an articulating mobile child (e.g. a folding cutter bar!),
        // articulating the child swings its full 3D lever arm `r.len()` perpendicular to the mount's pin axis!
        let has_mobile_child = small
            .iter()
            .any(|&i| parts[i].submodel != sub_det && is_declared_mobile_sub(&parts[i].submodel));
        let r_eff_ldu = if has_mobile_child {
            r.len().max(r_max_perp)
        } else {
            r_perp_ldu.max(0.75 * r_max_perp)
        };
        let r_perp_m = r_perp_ldu * LDU_TO_M;
        let r_eff_m = r_eff_ldu * LDU_TO_M;

        // Gravity torque around pin axis (+Y is down in LDraw!)
        let f_grav = Vec3::new(0.0, mass_kg * GRAVITY, 0.0);
        let tau_grav_rest = r.cross(f_grav).dot(pin_ax).abs() * LDU_TO_M;
        let tau_grav = if has_mobile_child {
            tau_grav_rest.max(mass_kg * GRAVITY * r_eff_m * 0.65)
        } else {
            tau_grav_rest
        };
        // Handling + actuation torque applied at outer reach perpendicular to pin axis
        let f_act = branch_actuation_force_n(&small, parts);
        let tau_handle = (0.65 * mass_kg * GRAVITY * r_perp_m) + (f_act * r_eff_m);
        let tau_demand = tau_grav + tau_handle;

        let pin_part_idx = if db.pin_segments.contains_key(&parts[anchor_node].part) {
            anchor_node
        } else {
            detached_node
        };

        if friction == Friction::Zero {
            if r_perp_ldu >= 8.0 {
                findings.push(StabilityFinding {
                    severity: Severity::Error,
                    code: "ZERO_FRICTION_SWIVEL",
                    part_idx: Some(pin_part_idx),
                    safety_factor: Some(0.0),
                    message: format!(
                        "Non-pivoting assembly ({} pcs, {:.1}g, lever={:.0} LDU) hangs on 1 FRICTIONLESS pin {} <-> {} — will spin freely!",
                        small.len(),
                        mass_g,
                        r_eff_ldu,
                        part_label(&parts[anchor_node]),
                        part_label(&parts[detached_node])
                    ),
                });
            }
            continue;
        }

        let sf = if tau_demand > 1e-6 {
            FRICTION_PIN_TORQUE_NM / tau_demand
        } else {
            999.0
        };
        if sf < 2.2 {
            let sev = if sf < 1.2 {
                Severity::Error
            } else {
                Severity::Warn
            };
            findings.push(StabilityFinding {
                severity: sev,
                code: if sf < 1.2 {
                    "SINGLE_PIN_OVERLOAD"
                } else {
                    "SINGLE_PIN_LOW_MARGIN"
                },
                part_idx: Some(pin_part_idx),
                safety_factor: Some(sf),
                message: format!(
                    "Single-pin cantilever SF={:.2} ({} pcs, {:.1}g, lever={:.0} LDU, demand={:.3} N·m vs cap={:.3} N·m) at {} <-> {} — lock with 2 separated pins or axle-locked coupler!",
                    sf,
                    small.len(),
                    mass_g,
                    r_eff_ldu,
                    tau_demand,
                    FRICTION_PIN_TORQUE_NM,
                    part_label(&parts[anchor_node]),
                    part_label(&parts[detached_node])
                ),
            });
        }
    }

    // -------------------------------------------------------------------------
    // CHECK 4: PURE-STUD THROAT PEEL & COLINEAR MULTI-PIN HINGE CUT
    // -------------------------------------------------------------------------
    // Contract all non-stud structural joints to identify the primary Pin/Axle Technic backbone
    let mut non_stud_adj: Vec<Vec<usize>> = vec![Vec::new(); n];
    for e in &audit.edges {
        if e.structural && e.kind != "STUD" && in_main.contains(&e.a) && in_main.contains(&e.b) {
            non_stud_adj[e.a].push(e.b);
            non_stud_adj[e.b].push(e.a);
        }
    }
    let mut ns_vis = vec![false; n];
    let mut ns_comps: Vec<Vec<usize>> = Vec::new();
    for &u in main_comp {
        if ns_vis[u] {
            continue;
        }
        let mut grp = Vec::new();
        let mut q = VecDeque::from([u]);
        ns_vis[u] = true;
        while let Some(cur) = q.pop_front() {
            grp.push(cur);
            for &nxt in &non_stud_adj[cur] {
                if !ns_vis[nxt] {
                    ns_vis[nxt] = true;
                    q.push_back(nxt);
                }
            }
        }
        ns_comps.push(grp);
    }
    ns_comps.sort_by(|a, b| b.len().cmp(&a.len()));
    let backbone: HashSet<usize> = ns_comps
        .first()
        .map(|c| c.iter().copied().collect())
        .unwrap_or_default();

    // Find connected stud-only islands in `main \ backbone`
    let mut stud_vis: HashSet<usize> = HashSet::new();
    let mut stud_islands: Vec<Vec<usize>> = Vec::new();
    for &u in main_comp {
        if backbone.contains(&u) || stud_vis.contains(&u) {
            continue;
        }
        let mut grp = Vec::new();
        let mut q = VecDeque::from([u]);
        stud_vis.insert(u);
        while let Some(cur) = q.pop_front() {
            grp.push(cur);
            for &(nxt, _) in &adj_all[cur] {
                if !backbone.contains(&nxt) && stud_vis.insert(nxt) {
                    q.push_back(nxt);
                }
            }
        }
        stud_islands.push(grp);
    }

    // Collect individual stud constraints for exact physical stud counting & footprint span
    for island in &stud_islands {
        if island.len() < 5 {
            continue;
        }
        let iset: HashSet<usize> = island.iter().copied().collect();
        let mut mass_g = 0.0;
        let mut com = Vec3::ZERO;
        for &i in island {
            let m = masses_g[i];
            mass_g += m;
            com = com.add(parts[i].pos.scale(m));
        }
        if mass_g < 10.0 {
            continue; // light decorative cluster
        }
        com = com.scale(1.0 / mass_g);
        let mass_kg = mass_g * 0.001;

        // Collect all individual physical stud constraints crossing between `iset` and `backbone`
        let mut studs: Vec<(Vec3, f64, usize)> = Vec::new();
        let mut anchor_bricks: HashSet<usize> = HashSet::new();
        for c in &audit.constraints {
            if let ConstraintKind::Stud { pos, .. } = c.kind {
                let a_in = iset.contains(&c.a);
                let b_in = iset.contains(&c.b);
                if a_in != b_in {
                    let anc = if a_in { c.b } else { c.a };
                    anchor_bricks.insert(anc);
                    let f_stud = if is_hollow_jumper(&parts[c.a].part)
                        || is_hollow_jumper(&parts[c.b].part)
                    {
                        HOLLOW_JUMPER_FORCE_N
                    } else {
                        NORMAL_STUD_FORCE_N
                    };
                    studs.push((pos, f_stud, anc));
                }
            }
        }

        // 4a. Pure-Stud Throat Peel Safety Factor
        if !studs.is_empty() {
            let mut sc = Vec3::ZERO;
            let (mut x_min, mut x_max) = (f64::INFINITY, f64::NEG_INFINITY);
            let (mut z_min, mut z_max) = (f64::INFINITY, f64::NEG_INFINITY);
            for &(sp, _, _) in &studs {
                sc = sc.add(sp);
                x_min = x_min.min(sp.x);
                x_max = x_max.max(sp.x);
                z_min = z_min.min(sp.z);
                z_max = z_max.max(sp.z);
            }
            sc = sc.scale(1.0 / studs.len() as f64);
            let dx = com.x - sc.x;
            let dy = com.y - sc.y;
            let dz = com.z - sc.z;
            let h_lev_ldu = dx.hypot(dz);
            let v_lev_ldu = dy.abs();
            let h_lev_m = h_lev_ldu * LDU_TO_M;
            let v_lev_m = v_lev_ldu * LDU_TO_M;

            // Tipping direction along horizontal lever (or along narrowest stud axis if centered)
            let u_tip = if h_lev_ldu > 2.0 {
                Vec3::new(dx / h_lev_ldu, 0.0, dz / h_lev_ldu)
            } else if (x_max - x_min) <= (z_max - z_min) {
                Vec3::new(1.0, 0.0, 0.0)
            } else {
                Vec3::new(0.0, 0.0, 1.0)
            };

            let mut tau_cap = 0.0;
            for &(sp, f_s, _) in &studs {
                let arm_m = (sp.sub(sc).dot(u_tip).abs() * LDU_TO_M).max(SINGLE_STUD_SELF_ARM_M);
                tau_cap += f_s * arm_m;
            }
            let f_act = branch_actuation_force_n(island, parts);
            let gravity_tension_mult = if dy > 10.0 { 1.4 } else { 1.0 };
            let tau_demand = gravity_tension_mult
                * (mass_kg * GRAVITY * (h_lev_m + 0.55 * v_lev_m)
                    + f_act * h_lev_m.hypot(v_lev_m));

            let sf = if tau_demand > 1e-6 {
                tau_cap / tau_demand
            } else {
                999.0
            };
            if sf < 1.8 {
                let sev = if sf < 1.0 {
                    Severity::Error
                } else {
                    Severity::Warn
                };
                let span_x = x_max - x_min;
                let span_z = z_max - z_min;
                let first_p = island[0];
                let subs: Vec<String> = {
                    let mut s: Vec<String> = island
                        .iter()
                        .map(|&i| parts[i].submodel.clone())
                        .collect();
                    s.sort();
                    s.dedup();
                    s
                };
                findings.push(StabilityFinding {
                    severity: sev,
                    code: if sf < 1.0 {
                        "STUD_THROAT_PEEL"
                    } else {
                        "STUD_THROAT_LOW_MARGIN"
                    },
                    part_idx: Some(first_p),
                    safety_factor: Some(sf),
                    message: format!(
                        "Pure-stud throat SF={:.2} ({} pcs, {:.1}g, subs=[{}]) held by {} stud(s) over span ({:.0}x{:.0} LDU) with lever={:.0} LDU (demand={:.3} N·m vs cap={:.3} N·m) — widen stud/pin base!",
                        sf,
                        island.len(),
                        mass_g,
                        subs.join(","),
                        studs.len(),
                        span_x,
                        span_z,
                        h_lev_ldu,
                        tau_demand,
                        tau_cap
                    ),
                });
            }
        }

        // 4b. Colinear Multi-Pin Hinge Cut (expand 1 hop through Technic anchor bricks,
        //     ignoring axial-sliding AxleFree bearings so loose shafts never mask a hinge line!)
        let mut expanded: HashSet<usize> = iset.clone();
        for &anc in &anchor_bricks {
            // Only absorb pure-mount Technic bricks (6541, 3700, 32000, 3701, 3894, 3702) anchored by pins
            if matches!(parts[anc].part.as_str(), "6541" | "3700" | "32000" | "3701" | "3894" | "3702") {
                expanded.insert(anc);
            }
        }
        // Collect ALL non-AxleFree constraints crossing out of `expanded`
        let mut crossing_pins: Vec<(Vec3, Vec3, Friction, usize)> = Vec::new();
        let mut has_non_pin_rigid_anchor = false;
        for c in &audit.constraints {
            let a_in = expanded.contains(&c.a);
            let b_in = expanded.contains(&c.b);
            if a_in == b_in {
                continue;
            }
            match c.kind {
                ConstraintKind::Pin { pos, axis, friction } => {
                    let pin_i = if db.pin_segments.contains_key(&parts[c.a].part) {
                        c.a
                    } else {
                        c.b
                    };
                    crossing_pins.push((pos, axis, friction, pin_i));
                }
                ConstraintKind::AxleFree { .. } => {
                    // Axial-sliding round-hole bearing has 0 vertical hold-down — never masks a colinear hinge!
                }
                _ => {
                    has_non_pin_rigid_anchor = true;
                }
            }
        }
        // Deduplicate pins by pin part index
        let mut uniq_pins: Vec<(Vec3, Vec3, Friction, usize)> = Vec::new();
        let mut seen_p: HashSet<usize> = HashSet::new();
        for item in crossing_pins {
            if seen_p.insert(item.3) {
                uniq_pins.push(item);
            }
        }

        if !has_non_pin_rigid_anchor && uniq_pins.len() >= 2 && mass_g >= 15.0 {
            // Test if all crossing pins are coaxial on a SINGLE shared 3D hinge line!
            let (p0, ax0, _, _) = uniq_pins[0];
            let all_coaxial = uniq_pins.iter().all(|&(pk, axk, _, _)| {
                if axk.dot(ax0).abs() < 0.98 {
                    return false;
                }
                let dv = pk.sub(p0);
                let along = dv.dot(ax0);
                let rad = (dv.len_sq() - along * along).max(0.0).sqrt();
                rad <= 4.0
            });
            if all_coaxial {
                let mut total_cap = 0.0;
                for &(_, _, fr, _) in &uniq_pins {
                    if fr != Friction::Zero {
                        total_cap += FRICTION_PIN_TORQUE_NM;
                    }
                }
                let r = com.sub(p0);
                let r_perp = r.sub(ax0.scale(r.dot(ax0)));
                let r_perp_ldu = r_perp.len();
                let f_grav = Vec3::new(0.0, mass_kg * GRAVITY, 0.0);
                let tau_grav = r.cross(f_grav).dot(ax0).abs() * LDU_TO_M;
                let f_act = branch_actuation_force_n(island, parts);
                let tau_demand = tau_grav + (0.65 * mass_kg * GRAVITY + f_act) * r_perp_ldu * LDU_TO_M;
                let sf = if tau_demand > 1e-6 {
                    total_cap / tau_demand
                } else {
                    999.0
                };
                if sf < 2.2 {
                    let sev = if sf < 1.2 {
                        Severity::Error
                    } else {
                        Severity::Warn
                    };
                    let pin_desc = uniq_pins
                        .iter()
                        .map(|&(_, _, _, pi)| part_label(&parts[pi]))
                        .collect::<Vec<_>>()
                        .join(" + ");
                    findings.push(StabilityFinding {
                        severity: sev,
                        code: "COLINEAR_PIN_HINGE",
                        part_idx: Some(uniq_pins[0].3),
                        safety_factor: Some(sf),
                        message: format!(
                            "Colinear {}-pin hinge line SF={:.2} ({} pcs, {:.1}g, lever={:.0} LDU, demand={:.3} N·m vs cap={:.3} N·m) on [{}] — add anchor at a second offset axis to stop pitching!",
                            uniq_pins.len(),
                            sf,
                            expanded.len(),
                            mass_g,
                            r_perp_ldu,
                            tau_demand,
                            total_cap,
                            pin_desc
                        ),
                    });
                }
            }
        }
    }

    // Sort findings cleanly: Errors first, then Warnings, sorted by lowest SF first
    findings.sort_by(|a, b| {
        let sa = match a.severity {
            Severity::Error => 0,
            Severity::Warn => 1,
            Severity::Info => 2,
        };
        let sb = match b.severity {
            Severity::Error => 0,
            Severity::Warn => 1,
            Severity::Info => 2,
        };
        sa.cmp(&sb).then_with(|| {
            a.safety_factor
                .unwrap_or(999.0)
                .total_cmp(&b.safety_factor.unwrap_or(999.0))
        })
    });

    StabilityReport {
        model_name: audit.model_name.clone(),
        part_count: n,
        total_mass_g,
        findings,
    }
}
