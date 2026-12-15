//! Physical LEGO mechanical joint extraction, realism verification & 6-DOF constraint generation.

use std::collections::{HashMap, HashSet, VecDeque};

use crate::ldraw::{HoleKind, PlacedPart, PortDb};
use crate::math::{
    point_to_segment_radial_and_t, segments_coaxial_overlap, to_local, to_world, Vec3,
};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Severity {
    Error,
    Warn,
    Info,
}

impl Severity {
    #[allow(dead_code)]
    pub fn as_str(self) -> &'static str {
        match self {
            Severity::Error => "ERROR",
            Severity::Warn => "WARN",
            Severity::Info => "INFO",
        }
    }
}

#[derive(Clone, Debug)]
pub struct Finding {
    pub severity: Severity,
    pub code: &'static str,
    #[allow(dead_code)]
    pub part_idx: Option<usize>,
    pub message: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Friction {
    Zero,
    High,
    Rigid,
}

/// Exact mechanical constraint semantics for 6-DOF tree-shaking rigidity analysis.
#[derive(Clone, Copy, Debug)]
pub enum ConstraintKind {
    /// 6/6 rigid weld (e.g., tire-on-rim, crank-2854 coupler, 2850b cylinder cradle on beam).
    Fixed,
    /// Stud-in-antistud at `pos` with outward stud normal `normal` (5/6; 2+ non-collinear studs = 6/6 weld).
    Stud { pos: Vec3, normal: Vec3 },
    /// Pin-in-pin-hole at `pos` along `axis` (5/6; frictionless = Zero, friction = High; 2+ separated pins = 6/6).
    Pin { pos: Vec3, axis: Vec3, friction: Friction },
    /// Axle gripped in `+` cross-hole (locks rotation + radial; friction resists axial pull-out).
    AxleGrip { pos: Vec3, axis: Vec3 },
    /// Axle riding in round pin-hole (locks radial + tilt; free spin; axial slide blocked iff `retained`).
    AxleFree { pos: Vec3, axis: Vec3, retained: bool },
    /// Bar gripped in clip jaw (locks radial + tilt; friction resists spin & slide along bar).
    BarClip { pos: Vec3, axis: Vec3 },
    /// Bar seated in open-stud / tube socket (locks radial + tilt; friction resists spin & pull-out).
    BarSocket { pos: Vec3, axis: Vec3 },
    /// Mechanical hinge 3937<->3938 (5/6 revolute around `axis` through `pos`).
    Hinge { pos: Vec3, axis: Vec3 },
    /// Towball 2736<->31794 (3/6 spherical pivot about `pos`).
    Towball { pos: Vec3 },
    /// Universal joint 61903 / 62519<->62520 (3/6 spherical/cardan center at `pos`).
    UJoint { pos: Vec3 },
}

#[derive(Clone, Debug)]
pub struct StructuralConstraint {
    pub a: usize,
    pub b: usize,
    pub kind: ConstraintKind,
    pub label: &'static str,
}

#[derive(Clone, Debug)]
pub struct JointEdge {
    pub a: usize,
    pub b: usize,
    pub kind: &'static str,
    pub structural: bool,
    #[allow(dead_code)]
    pub detail: String,
    #[allow(dead_code)]
    pub error_ldu: f64,
}

#[derive(Clone, Debug)]
pub struct ConnectionAudit {
    #[allow(dead_code)]
    pub model_name: String,
    pub part_count: usize,
    pub edges: Vec<JointEdge>,
    pub constraints: Vec<StructuralConstraint>,
    pub verified_pairs: HashSet<(usize, usize)>,
    pub findings: Vec<Finding>,
    pub islands: Vec<Vec<usize>>,
    pub joint_counts: HashMap<&'static str, usize>,
}

impl ConnectionAudit {
    pub fn errors(&self) -> Vec<&Finding> {
        self.findings
            .iter()
            .filter(|f| f.severity == Severity::Error)
            .collect()
    }

    pub fn warnings(&self) -> Vec<&Finding> {
        self.findings
            .iter()
            .filter(|f| f.severity == Severity::Warn)
            .collect()
    }
}

pub fn part_label(p: &PlacedPart) -> String {
    if p.comment.is_empty() {
        format!(
            "#{} {}:{} @ ({:.1},{:.1},{:.1})",
            p.idx, p.submodel, p.part, p.pos.x, p.pos.y, p.pos.z
        )
    } else {
        format!(
            "#{} {}:{} ({}) @ ({:.1},{:.1},{:.1})",
            p.idx, p.submodel, p.part, p.comment, p.pos.x, p.pos.y, p.pos.z
        )
    }
}

pub fn is_loose_cargo_part(p: &PlacedPart) -> bool {
    let lo = p.comment.to_ascii_lowercase();
    p.submodel.ends_with("_cargo")
        || lo.contains("firewood log")
        || lo.contains("loose cargo")
        || lo.contains("gravity cargo")
}

#[derive(Clone, Copy)]
struct WorldStud {
    part_idx: usize,
    pos: Vec3,
    up: Vec3,
}

#[derive(Clone, Copy)]
struct WorldHole {
    part_idx: usize,
    p0: Vec3,
    p1: Vec3,
    kind: HoleKind,
}

#[derive(Clone, Copy)]
struct WorldBar {
    part_idx: usize,
    p0: Vec3,
    p1: Vec3,
    structural: bool,
}

#[derive(Clone, Copy)]
struct WorldSeg {
    part_idx: usize,
    p0: Vec3,
    p1: Vec3,
}

pub fn analyze_connections(
    parts: &[PlacedPart],
    db: &PortDb,
    model_name: &str,
    is_standalone_impl: bool,
    strict_rigidity: bool,
) -> ConnectionAudit {
    let mut world_studs: Vec<WorldStud> = Vec::with_capacity(parts.len() * 4);
    let mut world_holes: Vec<WorldHole> = Vec::with_capacity(parts.len() * 4);
    let mut world_bars: Vec<WorldBar> = Vec::new();
    let mut world_clips: Vec<WorldSeg> = Vec::new();
    let mut world_sockets: Vec<WorldSeg> = Vec::new();

    for p in parts {
        let (studs, holes) = db.get_part_ports(&p.part);
        for sp in studs {
            world_studs.push(WorldStud {
                part_idx: p.idx,
                pos: to_world(p.pos, p.rot, sp.pos),
                up: p.rot.mul_vec(sp.up).norm(),
            });
        }
        for hp in holes {
            world_holes.push(WorldHole {
                part_idx: p.idx,
                p0: to_world(p.pos, p.rot, hp.p0),
                p1: to_world(p.pos, p.rot, hp.p1),
                kind: hp.kind,
            });
        }
        if let Some(bs) = db.bar_segments.get(&p.part) {
            for b in bs {
                world_bars.push(WorldBar {
                    part_idx: p.idx,
                    p0: to_world(p.pos, p.rot, b.p0),
                    p1: to_world(p.pos, p.rot, b.p1),
                    structural: b.structural,
                });
            }
        }
        if let Some(cs) = db.clip_jaws.get(&p.part) {
            for c in cs {
                world_clips.push(WorldSeg {
                    part_idx: p.idx,
                    p0: to_world(p.pos, p.rot, c.p0),
                    p1: to_world(p.pos, p.rot, c.p1),
                });
            }
        }
        if let Some(ss) = db.bar_sockets.get(&p.part) {
            for s in ss {
                world_sockets.push(WorldSeg {
                    part_idx: p.idx,
                    p0: to_world(p.pos, p.rot, s.p0),
                    p1: to_world(p.pos, p.rot, s.p1),
                });
            }
        }
    }

    let mut edges: Vec<JointEdge> = Vec::new();
    let mut constraints: Vec<StructuralConstraint> = Vec::new();
    let mut verified_pairs: HashSet<(usize, usize)> = HashSet::new();
    let mut edge_dedup: HashSet<(usize, usize, &'static str)> = HashSet::new();
    let mut findings: Vec<Finding> = Vec::new();

    let mut add_edge = |a: usize,
                        b: usize,
                        kind: &'static str,
                        structural: bool,
                        detail: String,
                        err: f64| {
        if a == b {
            return;
        }
        let pair = (a.min(b), a.max(b));
        verified_pairs.insert(pair);
        if edge_dedup.insert((pair.0, pair.1, kind)) {
            edges.push(JointEdge {
                a,
                b,
                kind,
                structural,
                detail,
                error_ldu: err,
            });
        }
    };

    // -------------------------------------------------------------------------
    // 1. STUD <-> ANTI-STUD (keeps EVERY distinct stud point for 6-DOF rigidity!)
    // -------------------------------------------------------------------------
    for p in parts {
        let Some(spec) = db.antistud_specs.get(&p.part) else {
            continue;
        };
        let mut clashes: Vec<String> = Vec::new();
        for ws in &world_studs {
            if ws.part_idx == p.idx {
                continue;
            }
            let ls = to_local(p.pos, p.rot, ws.pos);
            let ld = p.rot.transpose().mul_vec(ws.up);
            if ld.y < -0.96 && (ls.y - spec.y_bot).abs() < 2.2 {
                let in_foot = if spec.is_round_1x1 {
                    ls.x.hypot(ls.z) < 13.8
                } else if let (Some((x0, x1)), Some((z0, z1))) = (spec.x_bounds, spec.z_bounds) {
                    ls.x > x0 - 3.5 && ls.x < x1 + 3.5 && ls.z > z0 - 3.5 && ls.z < z1 + 3.5
                } else {
                    ls.x.abs() < spec.hx + 3.5 && ls.z.abs() < spec.hz + 3.5
                };
                if !in_foot {
                    continue;
                }
                let best_err = spec
                    .valid_xz
                    .iter()
                    .map(|&(vx, vz)| (ls.x - vx).hypot(ls.z - vz))
                    .fold(f64::INFINITY, f64::min);
                if best_err <= 1.6 {
                    add_edge(
                        ws.part_idx,
                        p.idx,
                        "STUD",
                        true,
                        format!("stud->{}@({:.0},{:.0})", p.part, ls.x, ls.z),
                        best_err,
                    );
                    constraints.push(StructuralConstraint {
                        a: ws.part_idx,
                        b: p.idx,
                        kind: ConstraintKind::Stud {
                            pos: ws.pos,
                            normal: ws.up,
                        },
                        label: "STUD",
                    });
                } else {
                    clashes.push(format!(
                        "{}@local({:.1},{:.1})",
                        parts[ws.part_idx].part, ls.x, ls.z
                    ));
                }
            } else if ld.y < -0.96 && !spec.stepped_xyz.is_empty() {
                for &(sx_c, sy_c, sz_c) in &spec.stepped_xyz {
                    if (ls.y - sy_c).abs() < 2.2 {
                        let err = (ls.x - sx_c).hypot(ls.z - sz_c);
                        if err <= 1.6 {
                            add_edge(
                                ws.part_idx,
                                p.idx,
                                "STUD",
                                true,
                                format!("stud->{}@({:.0},{:.0},{:.0})", p.part, ls.x, ls.y, ls.z),
                                err,
                            );
                            constraints.push(StructuralConstraint {
                                a: ws.part_idx,
                                b: p.idx,
                                kind: ConstraintKind::Stud {
                                    pos: ws.pos,
                                    normal: ws.up,
                                },
                                label: "STUD",
                            });
                            break;
                        }
                    }
                }
            }
        }
        if !clashes.is_empty() {
            findings.push(Finding {
                severity: Severity::Error,
                code: "STUD_CLASH",
                part_idx: Some(p.idx),
                message: format!(
                    "{} bottom hit by off-grid/blocked studs: {}",
                    part_label(p),
                    clashes.join(", ")
                ),
            });
        }
    }

    // 1b. Opposing stud-vs-stud direct collision check
    for i in 0..world_studs.len() {
        let si = world_studs[i];
        let tip_i = si.pos.add(si.up.scale(2.0));
        for j in (i + 1)..world_studs.len() {
            let sj = world_studs[j];
            if si.part_idx == sj.part_idx {
                continue;
            }
            if (si.pos.x - sj.pos.x).abs() > 12.0
                || (si.pos.y - sj.pos.y).abs() > 12.0
                || (si.pos.z - sj.pos.z).abs() > 12.0
            {
                continue;
            }
            let tip_j = sj.pos.add(sj.up.scale(2.0));
            if tip_i.dist(tip_j) < 6.5 && si.up.dot(sj.up) < -0.5 {
                findings.push(Finding {
                    severity: Severity::Error,
                    code: "STUD_INTERFERENCE",
                    part_idx: Some(si.part_idx),
                    message: format!(
                        "Opposing stud clash: {} <-> {}",
                        part_label(&parts[si.part_idx]),
                        part_label(&parts[sj.part_idx])
                    ),
                });
            }
        }
    }

    // -------------------------------------------------------------------------
    // 2. PIN <-> PIN-HOLE (exact 1L segment check + DOUBLE_PIN_HOLE)
    // -------------------------------------------------------------------------
    let mut pin_hole_occupants: HashMap<usize, Vec<usize>> = HashMap::new();
    for p in parts {
        let Some(segs) = db.pin_segments.get(&p.part) else {
            continue;
        };
        let pin_friction = match p.part.as_str() {
            "3673" | "32556" | "4274" | "3749" => Friction::Zero,
            _ => Friction::High,
        };
        let mut engaged_all: HashSet<usize> = HashSet::new();
        for seg in segs {
            let wc = to_world(p.pos, p.rot, seg.center);
            let wax = p.rot.mul_vec(seg.axis).norm();
            let wp0 = wc.add(wax.scale(-seg.half_len));
            let wp1 = wc.add(wax.scale(seg.half_len));
            let mut seg_hit = false;
            for (h_idx, wh) in world_holes.iter().enumerate() {
                if wh.part_idx == p.idx || wh.kind != HoleKind::Pin {
                    continue;
                }
                let (ok, rad, ov) = segments_coaxial_overlap(wp0, wp1, wh.p0, wh.p1, 2.0, 0.98);
                if ok && ov >= 4.0 {
                    seg_hit = true;
                    engaged_all.insert(wh.part_idx);
                    pin_hole_occupants.entry(h_idx).or_default().push(p.idx);
                    add_edge(
                        p.idx,
                        wh.part_idx,
                        "PIN",
                        true,
                        format!("{}({})->{}", p.part, seg.label, parts[wh.part_idx].part),
                        rad,
                    );
                    constraints.push(StructuralConstraint {
                        a: p.idx,
                        b: wh.part_idx,
                        kind: ConstraintKind::Pin {
                            pos: wc,
                            axis: wax,
                            friction: pin_friction,
                        },
                        label: "PIN",
                    });
                }
            }
            if !seg_hit {
                let cmt_lo = p.comment.to_ascii_lowercase();
                let is_ext_hitch = p.part == "15100"
                    && is_standalone_impl
                    && (cmt_lo.contains("quick-hitch") || cmt_lo.contains("ackerschiene"));
                if is_ext_hitch {
                    findings.push(Finding {
                        severity: Severity::Info,
                        code: "EXTERNAL_HITCH_PORT",
                        part_idx: Some(p.idx),
                        message: format!(
                            "Standalone implement coupler pin ready for tractor: {}",
                            part_label(p)
                        ),
                    });
                } else {
                    findings.push(Finding {
                        severity: Severity::Error,
                        code: "PIN_EMPTY_SEGMENT",
                        part_idx: Some(p.idx),
                        message: format!(
                            "{} segment '{}' @ ({:.1},{:.1},{:.1}) has NO aligned pin hole!",
                            part_label(p),
                            seg.label,
                            wc.x,
                            wc.y,
                            wc.z
                        ),
                    });
                }
            }
        }
        if matches!(p.part.as_str(), "2780" | "3673" | "6558") && engaged_all.len() < 2 {
            findings.push(Finding {
                severity: Severity::Error,
                code: "PIN_SINGLE_PART",
                part_idx: Some(p.idx),
                message: format!(
                    "{} only engages {} part(s) (must join >=2 parts!)",
                    part_label(p),
                    engaged_all.len()
                ),
            });
        }
    }

    for (h_idx, mut occ) in pin_hole_occupants {
        occ.sort_unstable();
        occ.dedup();
        if occ.len() > 1 {
            let wh = world_holes[h_idx];
            let mid = wh.p0.add(wh.p1).scale(0.5);
            let desc = occ
                .iter()
                .map(|&pi| part_label(&parts[pi]))
                .collect::<Vec<_>>()
                .join(" & ");
            findings.push(Finding {
                severity: Severity::Error,
                code: "DOUBLE_PIN_HOLE",
                part_idx: Some(wh.part_idx),
                message: format!(
                    "Multiple pins inserted into the same hole of {} @ ({:.1},{:.1},{:.1}): {}",
                    part_label(&parts[wh.part_idx]),
                    mid.x,
                    mid.y,
                    mid.z,
                    desc
                ),
            });
        }
    }

    // -------------------------------------------------------------------------
    // 3. AXLE <-> AXLE_HOLE / PIN_HOLE (record match intervals for Section 7c)
    // -------------------------------------------------------------------------
    let mut part_has_axle: HashSet<usize> = HashSet::new();
    let mut axle_hits_map: HashMap<usize, HashSet<usize>> = HashMap::new();
    // (hole_part_idx, kind, lo_norm, hi_norm, hole_mid, ax_dir)
    let mut axle_hole_matches: HashMap<usize, Vec<(usize, HoleKind, f64, f64, Vec3, Vec3)>> =
        HashMap::new();

    for p in parts {
        let Some(aseg) = db.axle_segments.get(&p.part) else {
            continue;
        };
        let wp0 = to_world(p.pos, p.rot, aseg.p0);
        let wp1 = to_world(p.pos, p.rot, aseg.p1);
        let ax_len = wp0.dist(wp1).max(1e-6);
        let ax_dir = wp1.sub(wp0).norm();
        let mut hits: HashSet<usize> = HashSet::new();
        for wh in &world_holes {
            if wh.part_idx == p.idx {
                continue;
            }
            let (ok, rad, ov) = segments_coaxial_overlap(wp0, wp1, wh.p0, wh.p1, 2.0, 0.98);
            if ok && ov >= 3.5 {
                hits.insert(wh.part_idx);
                part_has_axle.insert(wh.part_idx);
                let kstr = match wh.kind {
                    HoleKind::Axle => "axle",
                    HoleKind::Pin => "pin",
                };
                add_edge(
                    p.idx,
                    wh.part_idx,
                    "AXLE",
                    true,
                    format!("{}->{}({})", p.part, parts[wh.part_idx].part, kstr),
                    rad,
                );
                let (_, t0, _) = point_to_segment_radial_and_t(wh.p0, wp0, wp1);
                let (_, t1, _) = point_to_segment_radial_and_t(wh.p1, wp0, wp1);
                let lo = t0.min(t1).max(0.0) / ax_len;
                let hi = t0.max(t1).min(ax_len) / ax_len;
                let mid = wh.p0.add(wh.p1).scale(0.5);
                axle_hole_matches
                    .entry(p.idx)
                    .or_default()
                    .push((wh.part_idx, wh.kind, lo, hi, mid, ax_dir));
            }
        }
        axle_hits_map.insert(p.idx, hits);
        if matches!(p.part.as_str(), "3749" | "43093") {
            let has_grip = axle_hole_matches
                .get(&p.idx)
                .map(|m| m.iter().any(|x| x.1 == HoleKind::Axle))
                .unwrap_or(false);
            if !has_grip {
                findings.push(Finding {
                    severity: Severity::Error,
                    code: "AXLE_PIN_NO_AXLE_GRIP",
                    part_idx: Some(p.idx),
                    message: format!("{} axle half does NOT engage any axle hole!", part_label(p)),
                });
            }
        }
    }

    // Multi-axle hubs (e.g. 57585 radial male axles)
    for p in parts {
        let Some(msegs) = db.multi_axle_segments.get(&p.part) else {
            continue;
        };
        for (s_idx, seg) in msegs.iter().enumerate() {
            let wp0 = to_world(p.pos, p.rot, seg.p0);
            let wp1 = to_world(p.pos, p.rot, seg.p1);
            let ax_dir = wp1.sub(wp0).norm();
            for wh in &world_holes {
                if wh.part_idx == p.idx {
                    continue;
                }
                let (ok, rad, ov) = segments_coaxial_overlap(wp0, wp1, wh.p0, wh.p1, 2.0, 0.98);
                if ok && ov >= 3.5 {
                    part_has_axle.insert(wh.part_idx);
                    let kstr = match wh.kind {
                        HoleKind::Axle => "axle",
                        HoleKind::Pin => "pin",
                    };
                    add_edge(
                        p.idx,
                        wh.part_idx,
                        "AXLE",
                        true,
                        format!("{}[arm{}]->{}({})", p.part, s_idx, parts[wh.part_idx].part, kstr),
                        rad,
                    );
                    let mid = wh.p0.add(wh.p1).scale(0.5);
                    let ck = match wh.kind {
                        HoleKind::Axle => ConstraintKind::AxleGrip { pos: mid, axis: ax_dir },
                        HoleKind::Pin => ConstraintKind::AxleFree {
                            pos: mid,
                            axis: ax_dir,
                            retained: false,
                        },
                    };
                    constraints.push(StructuralConstraint {
                        a: p.idx,
                        b: wh.part_idx,
                        kind: ck,
                        label: "AXLE",
                    });
                }
            }
        }
    }

    // Built-in differential spider cross-pin inside 62821 cage
    for dp in parts.iter().filter(|p| p.part == "62821") {
        for sp in parts.iter().filter(|p| p.part == "6589") {
            if dp.pos.dist(sp.pos) <= 20.0 {
                part_has_axle.insert(sp.idx);
                add_edge(
                    dp.idx,
                    sp.idx,
                    "AXLE",
                    true,
                    "6589-on-62821-spider-pin".to_string(),
                    0.0,
                );
                let sp_ax = sp.rot.mul_vec(Vec3::new(0.0, 0.0, 1.0)).norm();
                constraints.push(StructuralConstraint {
                    a: dp.idx,
                    b: sp.idx,
                    kind: ConstraintKind::Pin {
                        pos: sp.pos,
                        axis: sp_ax,
                        friction: Friction::Zero,
                    },
                    label: "DIFF_SPIDER",
                });
            }
        }
    }

    for p in parts {
        if db.axle_required_parts.contains(&p.part) && !part_has_axle.contains(&p.idx) {
            findings.push(Finding {
                severity: Severity::Error,
                code: "MISSING_AXLE",
                part_idx: Some(p.idx),
                message: format!(
                    "{} requires a coaxial axle through its axle hole, but NONE found!",
                    part_label(p)
                ),
            });
        }
    }

    // -------------------------------------------------------------------------
    // 4. BAR <-> CLIP JAW & BAR <-> OPEN-STUD / TUBE SOCKET
    // -------------------------------------------------------------------------
    let mut bar_held: HashSet<usize> = HashSet::new();
    let mut clip_engaged: HashSet<usize> = HashSet::new();

    for (ci_idx, wc) in world_clips.iter().enumerate() {
        for wb in &world_bars {
            if wc.part_idx == wb.part_idx {
                continue;
            }
            let (ok, rad, ov) = segments_coaxial_overlap(wc.p0, wc.p1, wb.p0, wb.p1, 2.6, 0.98);
            if ok && ov >= 2.0 {
                clip_engaged.insert(ci_idx);
                bar_held.insert(wb.part_idx);
                add_edge(
                    wc.part_idx,
                    wb.part_idx,
                    "BAR_CLIP",
                    true,
                    format!("{} grips {}", parts[wc.part_idx].part, parts[wb.part_idx].part),
                    rad,
                );
                let mid = wc.p0.add(wc.p1).scale(0.5);
                let ax = wb.p1.sub(wb.p0).norm();
                constraints.push(StructuralConstraint {
                    a: wc.part_idx,
                    b: wb.part_idx,
                    kind: ConstraintKind::BarClip { pos: mid, axis: ax },
                    label: "BAR_CLIP",
                });
            }
        }
    }

    for ws in &world_sockets {
        for wb in &world_bars {
            if ws.part_idx == wb.part_idx {
                continue;
            }
            let (ok, rad, ov) = segments_coaxial_overlap(ws.p0, ws.p1, wb.p0, wb.p1, 2.2, 0.98);
            if ok && ov >= 2.0 {
                bar_held.insert(wb.part_idx);
                add_edge(
                    ws.part_idx,
                    wb.part_idx,
                    "BAR_SOCKET",
                    true,
                    format!("{} in {}", parts[wb.part_idx].part, parts[ws.part_idx].part),
                    rad,
                );
                let mid = ws.p0.add(ws.p1).scale(0.5);
                let ax = wb.p1.sub(wb.p0).norm();
                constraints.push(StructuralConstraint {
                    a: ws.part_idx,
                    b: wb.part_idx,
                    kind: ConstraintKind::BarSocket { pos: mid, axis: ax },
                    label: "BAR_SOCKET",
                });
            }
        }
    }

    for (ci_idx, wc) in world_clips.iter().enumerate() {
        if !clip_engaged.contains(&ci_idx) {
            findings.push(Finding {
                severity: Severity::Error,
                code: "CLIP_EMPTY",
                part_idx: Some(wc.part_idx),
                message: format!(
                    "{} clip jaw does NOT grip any aligned bar!",
                    part_label(&parts[wc.part_idx])
                ),
            });
        }
    }

    for wb in &world_bars {
        if wb.structural && !bar_held.contains(&wb.part_idx) {
            findings.push(Finding {
                severity: Severity::Error,
                code: "BAR_UNHELD",
                part_idx: Some(wb.part_idx),
                message: format!(
                    "{} is NOT gripped by any clip or seated in any bar socket!",
                    part_label(&parts[wb.part_idx])
                ),
            });
        }
    }

    // -------------------------------------------------------------------------
    // 5. HINGE 3937 <-> 3938
    // -------------------------------------------------------------------------
    let hinge_bases: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "3937").collect();
    let hinge_tops: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "3938").collect();
    for ht in &hinge_tops {
        let tp = to_world(ht.pos, ht.rot, Vec3::new(0.0, 10.0, 0.0));
        let tax = ht.rot.mul_vec(Vec3::new(1.0, 0.0, 0.0)).norm();
        let mut matched = false;
        for hb in &hinge_bases {
            let bp = to_world(hb.pos, hb.rot, Vec3::new(0.0, 10.0, 0.0));
            let bax = hb.rot.mul_vec(Vec3::new(1.0, 0.0, 0.0)).norm();
            let d = tp.dist(bp);
            if d <= 2.5 && tax.dot(bax).abs() >= 0.98 {
                add_edge(
                    hb.idx,
                    ht.idx,
                    "HINGE",
                    true,
                    format!("3937<->3938 pivot err={:.2}", d),
                    d,
                );
                constraints.push(StructuralConstraint {
                    a: hb.idx,
                    b: ht.idx,
                    kind: ConstraintKind::Hinge { pos: bp, axis: bax },
                    label: "HINGE",
                });
                matched = true;
            }
        }
        if !matched {
            findings.push(Finding {
                severity: Severity::Error,
                code: "HINGE_UNMATED",
                part_idx: Some(ht.idx),
                message: format!("{} pivot has NO matching 3937 hinge base!", part_label(ht)),
            });
        }
    }

    // -------------------------------------------------------------------------
    // 6. TOWBALL 2736 <-> SOCKET 31794 (position + open +Y socket mouth cone!)
    // -------------------------------------------------------------------------
    let balls: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "2736").collect();
    let arms: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "31794").collect();
    for tb in &balls {
        let bpos = to_world(tb.pos, tb.rot, Vec3::new(-12.0, 0.0, 0.0));
        let stem_dir = tb.rot.mul_vec(Vec3::new(1.0, 0.0, 0.0)).norm();
        let mut matched = false;
        for arm in &arms {
            let spos = to_world(arm.pos, arm.rot, Vec3::new(0.0, 0.0, -80.0));
            let d = bpos.dist(spos);
            if d <= 3.0 {
                // 31794 open snap-in mouth faces local +Y; -Y is a solid closed dome cap and +-X are solid side walls.
                let mouth_dir = arm.rot.mul_vec(Vec3::new(0.0, 1.0, 0.0)).norm();
                let cos_ang = stem_dir.dot(mouth_dir).clamp(-1.0, 1.0);
                let ang_deg = cos_ang.acos().to_degrees();
                if ang_deg <= 35.0 {
                    add_edge(
                        tb.idx,
                        arm.idx,
                        "TOWBALL",
                        true,
                        format!("2736<->31794 err={:.2} ang={:.1}deg", d, ang_deg),
                        d,
                    );
                    constraints.push(StructuralConstraint {
                        a: tb.idx,
                        b: arm.idx,
                        kind: ConstraintKind::Towball { pos: bpos },
                        label: "TOWBALL",
                    });
                } else {
                    findings.push(Finding {
                        severity: Severity::Error,
                        code: "TOWBALL_SOCKET_ORIENTATION",
                        part_idx: Some(arm.idx),
                        message: format!(
                            "{} stem exits at {:.1}° from {} open +Y socket mouth (max 35° — socket is inverted or 90°-sideways!)",
                            part_label(tb),
                            ang_deg,
                            part_label(arm),
                        ),
                    });
                }
                matched = true;
            }
        }
        if !matched {
            findings.push(Finding {
                severity: Severity::Error,
                code: "TOWBALL_UNMATED",
                part_idx: Some(tb.idx),
                message: format!(
                    "{} ball @ ({:.1},{:.1},{:.1}) has NO matching 31794 socket!",
                    part_label(tb),
                    bpos.x,
                    bpos.y,
                    bpos.z
                ),
            });
        }
    }

    // -------------------------------------------------------------------------
    // 7. TIRE <-> RIM (rigid 6-DOF friction clamp!)
    // -------------------------------------------------------------------------
    let tires: Vec<&PlacedPart> = parts
        .iter()
        .filter(|p| db.tire_parts.contains(&p.part))
        .collect();
    let rims: Vec<&PlacedPart> = parts
        .iter()
        .filter(|p| db.rim_parts.contains(&p.part))
        .collect();
    for t in &tires {
        let tax = t.rot.mul_vec(Vec3::new(0.0, 0.0, 1.0)).norm();
        let mut matched = false;
        for r in &rims {
            if !db.valid_tire_rim.contains(&(t.part.clone(), r.part.clone())) {
                continue;
            }
            let rax = r.rot.mul_vec(Vec3::new(0.0, 0.0, 1.0)).norm();
            let dv = t.pos.sub(r.pos);
            let along = dv.dot(rax).abs();
            let rad = (dv.len_sq() - along * along).max(0.0).sqrt();
            if tax.dot(rax).abs() >= 0.99 && rad <= 2.0 && along <= 12.0 {
                add_edge(
                    t.idx,
                    r.idx,
                    "TIRE_RIM",
                    true,
                    format!("{} on {}", t.part, r.part),
                    rad,
                );
                constraints.push(StructuralConstraint {
                    a: t.idx,
                    b: r.idx,
                    kind: ConstraintKind::Fixed,
                    label: "TIRE_RIM",
                });
                matched = true;
            }
        }
        if !matched {
            findings.push(Finding {
                severity: Severity::Error,
                code: "TIRE_NO_RIM",
                part_idx: Some(t.idx),
                message: format!("{} is NOT seated coaxially on a matching rim!", part_label(t)),
            });
        }
    }

    // -------------------------------------------------------------------------
    // 7b. UNIVERSAL JOINT 61903 & ARTICULATED 62519/62520
    // -------------------------------------------------------------------------
    let mut ujoint_bends: Vec<(usize, usize, f64)> = Vec::new();
    for uj in parts.iter().filter(|p| p.part == "61903") {
        let uj_ax = uj.rot.mul_vec(Vec3::new(0.0, 0.0, 1.0)).norm();
        for ap in parts {
            let Some(aseg) = db.axle_segments.get(&ap.part) else {
                continue;
            };
            let wp0 = to_world(ap.pos, ap.rot, aseg.p0);
            let wp1 = to_world(ap.pos, ap.rot, aseg.p1);
            let a_ax = wp1.sub(wp0).norm();
            let cos_ang = uj_ax.dot(a_ax).abs();
            if cos_ang >= 0.70 {
                let (rad, t, l) = point_to_segment_radial_and_t(uj.pos, wp0, wp1);
                if rad <= 3.0 && t >= -25.0 && t <= l + 25.0 {
                    let bend_deg = cos_ang.min(1.0).acos().to_degrees();
                    add_edge(
                        uj.idx,
                        ap.idx,
                        "UJOINT",
                        true,
                        format!("61903<->{} bend={:.1}deg", ap.part, bend_deg),
                        rad,
                    );
                    ujoint_bends.push((uj.idx, ap.idx, bend_deg));
                    constraints.push(StructuralConstraint {
                        a: uj.idx,
                        b: ap.idx,
                        kind: ConstraintKind::UJoint { pos: uj.pos },
                        label: "UJOINT",
                    });
                    if let Some(hits) = axle_hits_map.get_mut(&ap.idx) {
                        hits.insert(uj.idx);
                    }
                    if l > 1e-6 {
                        let tc = t.clamp(0.0, l) / l;
                        axle_hole_matches.entry(ap.idx).or_default().push((
                            uj.idx,
                            HoleKind::Axle,
                            (tc - 0.1).max(0.0),
                            (tc + 0.1).min(1.0),
                            uj.pos,
                            a_ax,
                        ));
                    }
                }
            }
        }
    }

    let spiders: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "62519").collect();
    let yokes: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "62520").collect();
    for sp in &spiders {
        let sp_ax = sp.rot.mul_vec(Vec3::new(0.0, 0.0, 1.0)).norm();
        let mut matched_yokes: Vec<&PlacedPart> = Vec::new();
        for yk in &yokes {
            let dist = sp.pos.dist(yk.pos);
            let yk_ax = yk.rot.mul_vec(Vec3::new(0.0, 0.0, 1.0)).norm();
            let cos_ang = sp_ax.dot(yk_ax).abs();
            if dist <= 1.2 && cos_ang >= 0.70 {
                let bend_deg = cos_ang.min(1.0).acos().to_degrees();
                add_edge(
                    sp.idx,
                    yk.idx,
                    "UJOINT",
                    true,
                    format!("62519<->62520 bend={:.1}deg", bend_deg),
                    dist,
                );
                ujoint_bends.push((sp.idx, yk.idx, bend_deg));
                constraints.push(StructuralConstraint {
                    a: sp.idx,
                    b: yk.idx,
                    kind: ConstraintKind::UJoint { pos: sp.pos },
                    label: "UJOINT",
                });
                matched_yokes.push(yk);
            }
        }
        if matched_yokes.len() < 2 {
            findings.push(Finding {
                severity: Severity::Error,
                code: "UJOINT_INCOMPLETE",
                part_idx: Some(sp.idx),
                message: format!(
                    "{} only connected to {}/2 62520 yokes!",
                    part_label(sp),
                    matched_yokes.len()
                ),
            });
        } else {
            for i in 0..matched_yokes.len() {
                for j in (i + 1)..matched_yokes.len() {
                    let (y1, y2) = (matched_yokes[i], matched_yokes[j]);
                    add_edge(
                        y1.idx,
                        y2.idx,
                        "UJOINT",
                        true,
                        "62520<->62520 shared-spider".to_string(),
                        y1.pos.dist(y2.pos),
                    );
                }
            }
        }
    }

    // Emit axle engagement checks + 7c AXIAL RETENTION & emit exact AxleGrip / AxleFree constraints!
    for p in parts {
        let Some(hits) = axle_hits_map.get(&p.idx) else {
            continue;
        };
        if hits.is_empty() {
            findings.push(Finding {
                severity: Severity::Error,
                code: "AXLE_UNMOUNTED",
                part_idx: Some(p.idx),
                message: format!("{} does NOT pass through ANY aligned hole!", part_label(p)),
            });
        } else if hits.len() == 1 && !matches!(p.part.as_str(), "2736" | "3749" | "43093" | "22961") {
            let only_idx = *hits.iter().next().unwrap();
            let only_p = &parts[only_idx];
            if p.comment.to_ascii_lowercase().contains("tow pin")
                || (only_p.part == "32013" && p.part == "32062")
            {
                findings.push(Finding {
                    severity: Severity::Info,
                    code: "REMOVABLE_TOW_PIN",
                    part_idx: Some(p.idx),
                    message: format!("Removable hitch/tow pin in clevis: {}", part_label(p)),
                });
            } else {
                findings.push(Finding {
                    severity: Severity::Warn,
                    code: "AXLE_SINGLE_PART",
                    part_idx: Some(p.idx),
                    message: format!(
                        "{} only engages 1 part ({} {})",
                        part_label(p),
                        only_p.part,
                        only_p.comment
                    ),
                });
            }
        }

        // Section 7c Axial Retention + constraint emission
        let Some(matches) = axle_hole_matches.get(&p.idx) else {
            continue;
        };
        let cmt_lo = p.comment.to_ascii_lowercase();
        let is_snap_or_tele = matches!(p.part.as_str(), "2736" | "3749" | "43093" | "22961")
            || cmt_lo.contains("piston rod")
            || cmt_lo.contains("telescoping")
            || cmt_lo.contains("sliding ram");

        let mut gmin = f64::INFINITY;
        let mut gmax = f64::NEG_INFINITY;
        let mut grips: Vec<(f64, f64, usize)> = Vec::new();
        let mut frees: Vec<(f64, f64, usize)> = Vec::new();
        for &(hi, hk, lo, hi_t, _, _) in matches {
            match hk {
                HoleKind::Axle => {
                    gmin = gmin.min(lo);
                    gmax = gmax.max(hi_t);
                    grips.push((lo, hi_t, hi));
                }
                HoleKind::Pin => frees.push((lo, hi_t, hi)),
            }
        }

        // Emit exact 6-DOF constraint for each hole on this axle!
        for &(hi, hk, lo, hi_t, mid, ax_dir) in matches {
            match hk {
                HoleKind::Axle => {
                    constraints.push(StructuralConstraint {
                        a: p.idx,
                        b: hi,
                        kind: ConstraintKind::AxleGrip { pos: mid, axis: ax_dir },
                        label: "AXLE_GRIP",
                    });
                }
                HoleKind::Pin => {
                    let mid_t = 0.5 * (lo + hi_t);
                    let bilaterally_retained = is_snap_or_tele
                        || (grips.len() >= 2 && mid_t >= gmin - 0.04 && mid_t <= gmax + 0.04)
                        || (grips.len() == 1 && mid_t >= gmin - 0.04 && mid_t <= gmax + 0.04);
                    constraints.push(StructuralConstraint {
                        a: p.idx,
                        b: hi,
                        kind: ConstraintKind::AxleFree {
                            pos: mid,
                            axis: ax_dir,
                            retained: bilaterally_retained,
                        },
                        label: "AXLE_FREE",
                    });
                }
            }
        }

        if is_snap_or_tele || frees.is_empty() {
            continue;
        }
        if grips.is_empty() {
            findings.push(Finding {
                severity: Severity::Error,
                code: "AXLE_NO_RETENTION",
                part_idx: Some(p.idx),
                message: format!(
                    "{} sits ONLY in round pin holes with ZERO axle-hole retainers/bushes — will slide right out!",
                    part_label(p)
                ),
            });
            continue;
        }
        if grips.len() == 1 {
            let (g0, g1, _) = grips[0];
            if frees.iter().all(|&(_, f1, _)| f1 <= g0 + 0.05)
                || frees.iter().all(|&(f0, _, _)| f0 >= g1 - 0.05)
            {
                findings.push(Finding {
                    severity: Severity::Error,
                    code: "AXLE_ONE_SIDED_SLIP",
                    part_idx: Some(p.idx),
                    message: format!(
                        "{} only grips 1 axle-hole on one side of round bearing(s) — use 3749/43093 axle-pin or add a retainer bush on the far side!",
                        part_label(p)
                    ),
                });
                continue;
            }
        }
        let unretained: Vec<String> = frees
            .iter()
            .filter_map(|&(f0, f1, hi)| {
                let mid_t = 0.5 * (f0 + f1);
                if mid_t < gmin - 0.04 || mid_t > gmax + 0.04 {
                    Some(format!("{}({})", parts[hi].part, parts[hi].comment))
                } else {
                    None
                }
            })
            .collect();
        if !unretained.is_empty() {
            findings.push(Finding {
                severity: Severity::Error,
                code: "AXLE_UNRETAINED_END",
                part_idx: Some(p.idx),
                message: format!(
                    "{} has free round-hole part(s) outside axial retainers ({}) — add a bush/half-bush or axle-locked beam!",
                    part_label(p),
                    unretained.join(", ")
                ),
            });
        }
    }

    // -------------------------------------------------------------------------
    // 8. ENGINE INTERNALS (2850b, 2851, 2852, 2853a, 2854)
    // -------------------------------------------------------------------------
    let cyls: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "2850b").collect();
    let pistons: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "2851").collect();
    let conrods: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "2852").collect();
    let cranks: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "2853a").collect();
    let beams: Vec<&PlacedPart> = parts
        .iter()
        .filter(|p| {
            matches!(
                p.part.as_str(),
                "32523" | "32316" | "32524" | "40490" | "32525" | "41239" | "32278"
            )
        })
        .collect();

    for c in &cyls {
        let bore_ax = c.rot.mul_vec(Vec3::new(0.0, 1.0, 0.0)).norm();
        for pi in &pistons {
            let lp = to_local(c.pos, c.rot, pi.pos);
            let r = lp.x.hypot(lp.z);
            if r <= 3.0 && (-6.0..=48.0).contains(&lp.y) {
                add_edge(c.idx, pi.idx, "ENGINE", true, "piston-in-2850b-bore".into(), r);
                constraints.push(StructuralConstraint {
                    a: c.idx,
                    b: pi.idx,
                    kind: ConstraintKind::AxleFree {
                        pos: pi.pos,
                        axis: bore_ax,
                        retained: false,
                    },
                    label: "PISTON_BORE",
                });
            }
        }
        for &slot_x in &[-20.0, 20.0] {
            let slot_w = to_world(c.pos, c.rot, Vec3::new(slot_x, 26.0, 0.0));
            for bp in &beams {
                let lb = to_local(bp.pos, bp.rot, slot_w);
                if lb.x.abs() <= 12.0 && lb.y.abs() <= 12.0 {
                    if let Some(holes_b) = db.explicit_holes.get(&bp.part) {
                        if !holes_b.is_empty() {
                            let zmin = holes_b.iter().map(|h| h.p0.z).fold(f64::INFINITY, f64::min);
                            let zmax = holes_b.iter().map(|h| h.p0.z).fold(f64::NEG_INFINITY, f64::max);
                            if lb.z >= zmin - 10.0 && lb.z <= zmax + 10.0 {
                                add_edge(
                                    c.idx,
                                    bp.idx,
                                    "ENGINE",
                                    true,
                                    "2850b-slot-on-beam".into(),
                                    lb.x.hypot(lb.y),
                                );
                                constraints.push(StructuralConstraint {
                                    a: c.idx,
                                    b: bp.idx,
                                    kind: ConstraintKind::Fixed,
                                    label: "CYL_MOUNT",
                                });
                            }
                        }
                    }
                }
            }
        }
    }

    for cr in &conrods {
        let wrist_w = to_world(cr.pos, cr.rot, Vec3::new(0.0, -40.0, 0.0));
        let cr_ax = cr.rot.mul_vec(Vec3::new(0.0, 0.0, 1.0)).norm();
        let mut w_ok = false;
        for pi in &pistons {
            let d = wrist_w.dist(pi.pos);
            if d <= 2.5 {
                add_edge(cr.idx, pi.idx, "ENGINE", true, format!("conrod-wrist-pin err={:.2}", d), d);
                constraints.push(StructuralConstraint {
                    a: cr.idx,
                    b: pi.idx,
                    kind: ConstraintKind::Pin {
                        pos: wrist_w,
                        axis: cr_ax,
                        friction: Friction::Zero,
                    },
                    label: "WRIST_PIN",
                });
                w_ok = true;
            }
        }
        if !w_ok {
            findings.push(Finding {
                severity: Severity::Error,
                code: "CONROD_NO_PISTON",
                part_idx: Some(cr.idx),
                message: format!("{} wrist-pin not inside any 2851 piston!", part_label(cr)),
            });
        }
        let mut c_ok = false;
        for ck in &cranks {
            let throw_w = to_world(ck.pos, ck.rot, Vec3::new(-10.0, 0.0, 0.0));
            let d = cr.pos.dist(throw_w);
            if d <= 6.0 {
                add_edge(
                    cr.idx,
                    ck.idx,
                    "ENGINE",
                    true,
                    format!("conrod-on-crank-throw err={:.2}", d),
                    d,
                );
                constraints.push(StructuralConstraint {
                    a: cr.idx,
                    b: ck.idx,
                    kind: ConstraintKind::Pin {
                        pos: throw_w,
                        axis: cr_ax,
                        friction: Friction::Zero,
                    },
                    label: "CRANK_THROW",
                });
                c_ok = true;
            }
        }
        if !c_ok {
            findings.push(Finding {
                severity: Severity::Error,
                code: "CONROD_NO_CRANK",
                part_idx: Some(cr.idx),
                message: format!("{} big-end not on any 2853a crank throw!", part_label(cr)),
            });
        }
    }

    for cc in parts.iter().filter(|p| p.part == "2854") {
        for hole_l in [Vec3::new(-10.0, 0.0, -5.0), Vec3::new(10.0, 0.0, 5.0)] {
            let hw = to_world(cc.pos, cc.rot, hole_l);
            for ck in &cranks {
                let tip_w = to_world(ck.pos, ck.rot, Vec3::new(-10.0, 0.0, 15.0));
                let d = hw.dist(tip_w);
                if d <= 2.5 {
                    add_edge(
                        cc.idx,
                        ck.idx,
                        "ENGINE",
                        true,
                        format!("crank-2854-coupler err={:.2}", d),
                        d,
                    );
                    constraints.push(StructuralConstraint {
                        a: cc.idx,
                        b: ck.idx,
                        kind: ConstraintKind::Fixed,
                        label: "CRANK_COUPLER",
                    });
                }
            }
        }
    }

    // -------------------------------------------------------------------------
    // 9. TRANSMISSION CLUTCH (18948 hub, 18947 ring, 18946 gear, 6641 fork)
    // Note: 6641-fork-in-18947 is NON-STRUCTURAL (engaging groove, does NOT clamp 6641!)
    // -------------------------------------------------------------------------
    let hubs_18948: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "18948").collect();
    let rings_18947: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "18947").collect();
    let gears_18946: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "18946").collect();
    let catches_6641: Vec<&PlacedPart> = parts.iter().filter(|p| p.part == "6641").collect();

    for rg in &rings_18947 {
        let rax = rg.rot.mul_vec(Vec3::new(0.0, 0.0, 1.0)).norm();
        let mut hub_ok = false;
        for hb in &hubs_18948 {
            let hax = hb.rot.mul_vec(Vec3::new(0.0, 0.0, 1.0)).norm();
            let dv = rg.pos.sub(hb.pos);
            let along = dv.dot(hax).abs();
            let rad = (dv.len_sq() - along * along).max(0.0).sqrt();
            if rax.dot(hax).abs() >= 0.99 && rad <= 1.5 && along <= 25.0 {
                add_edge(rg.idx, hb.idx, "CLUTCH", true, format!("18947-on-18948 axial={:.1}", along), rad);
                constraints.push(StructuralConstraint {
                    a: rg.idx,
                    b: hb.idx,
                    kind: ConstraintKind::AxleGrip { pos: rg.pos, axis: hax },
                    label: "CLUTCH_RING_HUB",
                });
                hub_ok = true;
            }
        }
        if !hub_ok {
            findings.push(Finding {
                severity: Severity::Error,
                code: "CLUTCH_RING_NO_HUB",
                part_idx: Some(rg.idx),
                message: format!("{} not riding on coaxial 18948 hub!", part_label(rg)),
            });
        }
        for cg in &gears_18946 {
            let cax = cg.rot.mul_vec(Vec3::new(0.0, 0.0, 1.0)).norm();
            let dv = rg.pos.sub(cg.pos);
            let along = dv.dot(cax).abs();
            let rad = (dv.len_sq() - along * along).max(0.0).sqrt();
            if rax.dot(cax).abs() >= 0.99 && rad <= 1.5 && along <= 36.0 {
                add_edge(rg.idx, cg.idx, "CLUTCH", false, format!("18947<->18946 clutch axial={:.1}", along), rad);
            }
        }
        for ct in &catches_6641 {
            let fork_w = to_world(ct.pos, ct.rot, Vec3::new(0.0, 0.0, -42.0));
            let dv = fork_w.sub(rg.pos);
            let along = dv.dot(rax).abs();
            let rad = (dv.len_sq() - along * along).max(0.0).sqrt();
            if along <= 12.0 && (10.0..=24.0).contains(&rad) {
                add_edge(
                    ct.idx,
                    rg.idx,
                    "CLUTCH",
                    false, // Non-clamping shift fork!
                    format!("6641-fork-in-18947 groove rad={:.1}", rad),
                    (rad - 16.0).abs(),
                );
            }
        }
    }

    for cg in &gears_18946 {
        let cax = cg.rot.mul_vec(Vec3::new(0.0, 0.0, 1.0)).norm();
        for hb in &hubs_18948 {
            let hax = hb.rot.mul_vec(Vec3::new(0.0, 0.0, 1.0)).norm();
            let dv = cg.pos.sub(hb.pos);
            let along = dv.dot(hax).abs();
            let rad = (dv.len_sq() - along * along).max(0.0).sqrt();
            if cax.dot(hax).abs() >= 0.99 && rad <= 1.5 && along <= 35.0 {
                add_edge(cg.idx, hb.idx, "CLUTCH", true, format!("18946-on-18948 axial={:.1}", along), rad);
                constraints.push(StructuralConstraint {
                    a: cg.idx,
                    b: hb.idx,
                    kind: ConstraintKind::AxleFree {
                        pos: cg.pos,
                        axis: hax,
                        retained: true,
                    },
                    label: "CLUTCH_GEAR_HUB",
                });
            }
        }
    }

    // -------------------------------------------------------------------------
    // 10. GEAR MESH (NON-STRUCTURAL! Gears transmit torque, NOT clamping!)
    // -------------------------------------------------------------------------
    let gears: Vec<(&PlacedPart, &crate::ldraw::GearSpec)> = parts
        .iter()
        .filter_map(|p| db.gear_specs.get(&p.part).map(|gs| (p, gs)))
        .collect();
    for i in 0..gears.len() {
        let (gi, gsi) = gears[i];
        let axi = gi.rot.mul_vec(gsi.axis).norm();
        for j in (i + 1)..gears.len() {
            let (gj, gsj) = gears[j];
            let axj = gj.rot.mul_vec(gsj.axis).norm();
            let dot_ax = axi.dot(axj).abs();
            let dv = gj.pos.sub(gi.pos);
            if dot_ax >= 0.98 && gsi.kind != "worm" && gsj.kind != "worm" {
                let along = dv.dot(axi).abs();
                let rad = (dv.len_sq() - along * along).max(0.0).sqrt();
                let target = gsi.radius + gsj.radius;
                if along <= 12.0 && (rad - target).abs() <= 3.0 {
                    add_edge(
                        gi.idx,
                        gj.idx,
                        "GEAR_MESH",
                        false, // Gear teeth do NOT structurally clamp sub-assemblies!
                        format!("{}<->{} center={:.1}", gi.part, gj.part, rad),
                        (rad - target).abs(),
                    );
                }
            } else if dot_ax <= 0.05 {
                let d_tot = dv.len();
                if gsi.kind == "worm" || gsj.kind == "worm" {
                    let (w_ax, s_ax, s_r, w_pos, s_pos) = if gsi.kind == "worm" {
                        (axi, axj, gsj.radius, gi.pos, gj.pos)
                    } else {
                        (axj, axi, gsi.radius, gj.pos, gi.pos)
                    };
                    let rel = s_pos.sub(w_pos);
                    let along_w = rel.dot(w_ax).abs();
                    let along_s = rel.dot(s_ax).abs();
                    let perp = (rel.len_sq() - along_w * along_w - along_s * along_s).max(0.0).sqrt();
                    if along_w <= 15.0 && along_s <= 10.0 && (perp - (s_r + 10.0)).abs() <= 4.0 {
                        add_edge(
                            gi.idx,
                            gj.idx,
                            "GEAR_MESH",
                            false,
                            format!("worm<->{} perp={:.1}", if gsi.kind == "worm" { &gj.part } else { &gi.part }, perp),
                            (perp - (s_r + 10.0)).abs(),
                        );
                    }
                } else if matches!(gsi.kind.as_str(), "bevel" | "diff" | "knob")
                    && matches!(gsj.kind.as_str(), "bevel" | "diff" | "knob")
                {
                    let ai = dv.dot(axi).abs();
                    let aj = dv.dot(axj).abs();
                    let rem = (dv.len_sq() - ai * ai - aj * aj).max(0.0).sqrt();
                    if rem <= 3.0 {
                        if (gsi.kind == "diff" || gsj.kind == "diff") && d_tot <= 42.0 {
                            add_edge(gi.idx, gj.idx, "GEAR_MESH", false, format!("diff mesh d={:.1}", d_tot), 0.0);
                        } else if (ai - gsj.radius).abs() <= 8.0 && (aj - gsi.radius).abs() <= 8.0 {
                            add_edge(
                                gi.idx,
                                gj.idx,
                                "GEAR_MESH",
                                false,
                                format!("bevel90 {}<->{}", gi.part, gj.part),
                                (ai - gsj.radius).hypot(aj - gsi.radius),
                            );
                        }
                    }
                }
            }
        }
    }

    // -------------------------------------------------------------------------
    // 11. STRUCTURAL-ONLY REAL JOINT CONNECTED COMPONENTS (excludes GEAR_MESH!)
    // -------------------------------------------------------------------------
    let mut joint_counts: HashMap<&'static str, usize> = HashMap::new();
    let mut struct_adj: Vec<Vec<(usize, &'static str)>> = vec![Vec::new(); parts.len()];
    for e in &edges {
        *joint_counts.entry(e.kind).or_insert(0) += 1;
        if e.structural {
            struct_adj[e.a].push((e.b, e.kind));
            struct_adj[e.b].push((e.a, e.kind));
        }
    }

    let mut visited = vec![false; parts.len()];
    let mut components: Vec<Vec<usize>> = Vec::new();
    for p in parts {
        if visited[p.idx] {
            continue;
        }
        let mut comp = Vec::new();
        let mut q = VecDeque::new();
        visited[p.idx] = true;
        q.push_back(p.idx);
        while let Some(u) = q.pop_front() {
            comp.push(u);
            for &(v, _) in &struct_adj[u] {
                if !visited[v] {
                    visited[v] = true;
                    q.push_back(v);
                }
            }
        }
        components.push(comp);
    }
    components.sort_by(|a, b| b.len().cmp(&a.len()));

    for comp in components.iter().skip(1) {
        let is_cargo = comp.iter().all(|&i| is_loose_cargo_part(&parts[i]));
        if is_cargo {
            findings.push(Finding {
                severity: Severity::Info,
                code: "GRAVITY_CARGO",
                part_idx: Some(comp[0]),
                message: format!(
                    "Gravity-resting loose cargo sub-assembly ({} pcs): {}",
                    comp.len(),
                    part_label(&parts[comp[0]])
                ),
            });
        } else {
            let desc = comp
                .iter()
                .take(4)
                .map(|&i| format!("{}:{}({})", parts[i].submodel, parts[i].part, parts[i].comment))
                .collect::<Vec<_>>()
                .join(", ");
            let more = if comp.len() > 4 {
                format!(" (+{} more)", comp.len() - 4)
            } else {
                String::new()
            };
            findings.push(Finding {
                severity: Severity::Error,
                code: "DISCONNECTED_ISLAND",
                part_idx: Some(comp[0]),
                message: format!(
                    "NOT structurally connected to main body (excluding non-clamping gear mesh) ({} pcs): {}{}",
                    comp.len(),
                    desc,
                    more
                ),
            });
        }
    }

    // -------------------------------------------------------------------------
    // 12. NON-90° ROTATED PART REALISM CHECK
    // -------------------------------------------------------------------------
    for p in parts {
        if p.rot.is_90deg(0.02) {
            continue;
        }
        let mut q = VecDeque::from([p.idx]);
        let mut seen = HashSet::from([p.idx]);
        let mut has_legal_pivot = false;
        while let Some(u) = q.pop_front() {
            for &(v, kind) in &struct_adj[u] {
                if matches!(
                    kind,
                    "HINGE" | "BAR_CLIP" | "BAR_SOCKET" | "TOWBALL" | "PIN" | "AXLE" | "UJOINT" | "TIRE_RIM" | "ENGINE" | "CLUTCH"
                ) {
                    has_legal_pivot = true;
                    break;
                }
                if kind == "STUD" && seen.insert(v) {
                    q.push_back(v);
                }
            }
            if has_legal_pivot {
                break;
            }
        }
        if !has_legal_pivot {
            findings.push(Finding {
                severity: Severity::Error,
                code: "ILLEGAL_TILT",
                part_idx: Some(p.idx),
                message: format!(
                    "Non-90° tilted part has NO hinge/clip/pin/axle/towball pivot: {}",
                    part_label(p)
                ),
            });
        }
    }

    // -------------------------------------------------------------------------
    // 13. DESIGN-RULE CHECKS (Ground clearance, PTO chain, U-joint bisection)
    // -------------------------------------------------------------------------
    let ground_tool_tags = ["wheel", "ground tool", "outrigger", "stabilizer", "bucket", "blade", "track"];
    for p in parts {
        if matches!(p.submodel.as_str(), "steering_tierod" | "front_axle_beam") && p.pos.y > -40.0 {
            findings.push(Finding {
                severity: Severity::Error,
                code: "LOW_GROUND_CLEARANCE",
                part_idx: Some(p.idx),
                message: format!(
                    "Low front undercarriage clearance (Y={:.1} > -40.0 LDU): {}",
                    p.pos.y,
                    part_label(p)
                ),
            });
        }
        if let Some(aseg) = db.axle_segments.get(&p.part) {
            let cmt_lo = p.comment.to_ascii_lowercase();
            let is_gt = matches!(
                p.submodel.as_str(),
                "mower_bar_hinged" | "mower_knife_blade" | "impl_plow_body" | "impl_roder_frame" | "impl_roder_spinner"
            ) || p.submodel.starts_with("impl_tedder_rotor")
                || ground_tool_tags.iter().any(|t| cmt_lo.contains(t));
            if !is_gt {
                let wp0 = to_world(p.pos, p.rot, aseg.p0);
                let wp1 = to_world(p.pos, p.rot, aseg.p1);
                let lowest_y = wp0.y.max(wp1.y);
                if lowest_y > -28.0 {
                    findings.push(Finding {
                        severity: Severity::Error,
                        code: "LOW_GROUND_CLEARANCE",
                        part_idx: Some(p.idx),
                        message: format!(
                            "Axle end dips too close to ground (Y={:.1} > -28.0 LDU): {}",
                            lowest_y,
                            part_label(p)
                        ),
                    });
                }
            }
        }
    }

    // 13b. PTO chain continuity
    let mut sub_edges: HashSet<(&str, &str)> = HashSet::new();
    for e in &edges {
        let sa = parts[e.a].submodel.as_str();
        let sb = parts[e.b].submodel.as_str();
        sub_edges.insert((sa, sb));
        sub_edges.insert((sb, sa));
    }
    let present_subs: HashSet<&str> = parts.iter().map(|p| p.submodel.as_str()).collect();
    if present_subs.contains("driveshaft_pto") {
        for prefix in ["impl_tedder_pto", "impl_roder_pto"] {
            if present_subs.contains(prefix) {
                let fuj = format!("{}_front_uj", prefix);
                let card = format!("{}_cardan", prefix);
                let ruj = format!("{}_rear_uj", prefix);
                for (sa, sb) in [
                    ("driveshaft_pto", fuj.as_str()),
                    (fuj.as_str(), card.as_str()),
                    (card.as_str(), ruj.as_str()),
                    (ruj.as_str(), prefix),
                ] {
                    if !sub_edges.contains(&(sa, sb)) {
                        findings.push(Finding {
                            severity: Severity::Error,
                            code: "PTO_CHAIN_BROKEN",
                            part_idx: None,
                            message: format!(
                                "Articulating PTO Zapfwelle chain broken between '{}' and '{}'!",
                                sa, sb
                            ),
                        });
                    }
                }
            }
        }
    }

    // 13c. U-joint angle bisection
    for (a, b, bend) in ujoint_bends {
        if bend > 21.0 {
            findings.push(Finding {
                severity: Severity::Warn,
                code: "UJOINT_UNBISECTED",
                part_idx: Some(a),
                message: format!(
                    "High single-side U-joint angle ({:.1}° > 21°; bisect or articulate 61903): {} <-> {}",
                    bend,
                    part_label(&parts[a]),
                    part_label(&parts[b])
                ),
            });
        }
    }

    // -------------------------------------------------------------------------
    // 14. RIGIDITY, ORIENTATION & DUPLICATE-PART AUDITS
    // -------------------------------------------------------------------------
    for p in parts {
        let d = p.rot.det();
        if d < 0.5 {
            findings.push(Finding {
                severity: Severity::Error,
                code: "MIRRORED_TRANSFORM",
                part_idx: Some(p.idx),
                message: format!(
                    "Negative/degenerate transform determinant (det={:.2}): {}",
                    d,
                    part_label(p)
                ),
            });
        }
    }

    let mut pos_buckets: HashMap<(&str, i64, i64, i64), Vec<usize>> = HashMap::new();
    for p in parts {
        let key = (
            p.part.as_str(),
            (p.pos.x / 2.0).round() as i64,
            (p.pos.y / 2.0).round() as i64,
            (p.pos.z / 2.0).round() as i64,
        );
        let entry = pos_buckets.entry(key).or_default();
        for &prev_i in entry.iter() {
            let prev = &parts[prev_i];
            if p.pos.dist(prev.pos) < 1.2 && p.rot.diff_l1(prev.rot) < 0.05 {
                findings.push(Finding {
                    severity: Severity::Error,
                    code: "DUPLICATE_PART",
                    part_idx: Some(p.idx),
                    message: format!(
                        "Coincident duplicate part overlapping {}: {}",
                        part_label(prev),
                        part_label(p)
                    ),
                });
            }
        }
        entry.push(p.idx);
    }

    // 14c/14d: Linear-time iterative Tarjan articulation-point audit on structural graph
    if let Some(main_comp) = components.first() {
        let in_main: HashSet<usize> = main_comp.iter().copied().collect();
        let mut adj_ids: HashMap<usize, Vec<usize>> = HashMap::with_capacity(in_main.len());
        for &u in main_comp {
            let mut nbrs: Vec<usize> = struct_adj[u]
                .iter()
                .map(|&(v, _)| v)
                .filter(|v| in_main.contains(v))
                .collect();
            nbrs.sort_unstable();
            nbrs.dedup();
            adj_ids.insert(u, nbrs);
        }
        if let Some(&root_node) = main_comp.iter().min() {
            let mut tin: HashMap<usize, usize> = HashMap::with_capacity(in_main.len());
            let mut low: HashMap<usize, usize> = HashMap::with_capacity(in_main.len());
            let mut parent: HashMap<usize, Option<usize>> = HashMap::with_capacity(in_main.len());
            let mut art_pts: HashSet<usize> = HashSet::new();
            let mut root_children = 0usize;
            let mut timer = 1usize;
            tin.insert(root_node, 0);
            low.insert(root_node, 0);
            parent.insert(root_node, None);
            let mut stack: Vec<(usize, usize)> = vec![(root_node, 0)];
            while let Some((u, ni)) = stack.last_mut() {
                let u_val = *u;
                let nbrs = &adj_ids[&u_val];
                if *ni < nbrs.len() {
                    let v = nbrs[*ni];
                    *ni += 1;
                    if parent[&u_val] == Some(v) {
                        continue;
                    }
                    if !tin.contains_key(&v) {
                        parent.insert(v, Some(u_val));
                        tin.insert(v, timer);
                        low.insert(v, timer);
                        timer += 1;
                        stack.push((v, 0));
                    } else {
                        let tv = tin[&v];
                        let lu = low.get_mut(&u_val).unwrap();
                        if tv < *lu {
                            *lu = tv;
                        }
                    }
                } else {
                    stack.pop();
                    if let Some(pu) = parent[&u_val] {
                        let lu = low[&u_val];
                        let lpu = low.get_mut(&pu).unwrap();
                        if lu < *lpu {
                            *lpu = lu;
                        }
                        if pu == root_node {
                            root_children += 1;
                        } else if lu >= tin[&pu] {
                            art_pts.insert(pu);
                        }
                    }
                }
            }
            if root_children >= 2 {
                art_pts.insert(root_node);
            }

            let is_rot_part = |part: &str| {
                db.tire_parts.contains(part)
                    || db.rim_parts.contains(part)
                    || db.gear_specs.contains_key(part)
                    || matches!(part, "4185" | "2819")
            };

            for p in parts {
                if !art_pts.contains(&p.idx) {
                    continue;
                }
                if !matches!(p.part.as_str(), "3673" | "32556" | "4274" | "2780" | "6558" | "89678") {
                    continue;
                }
                let nbrs = &adj_ids[&p.idx];
                if nbrs.len() < 2 {
                    continue;
                }
                let mut seen_b: HashSet<usize> = HashSet::from([p.idx, nbrs[0]]);
                let mut q_b = VecDeque::from([nbrs[0]]);
                while let Some(u) = q_b.pop_front() {
                    for &v in &adj_ids[&u] {
                        if seen_b.insert(v) {
                            q_b.push_back(v);
                        }
                    }
                }
                if seen_b.len() == in_main.len() {
                    continue;
                }
                let mut branches: Vec<Vec<usize>> = Vec::new();
                branches.push(seen_b.iter().copied().filter(|&x| x != p.idx).collect());
                let mut rem_seen: HashSet<usize> = HashSet::new();
                for &cand in main_comp {
                    if seen_b.contains(&cand) || rem_seen.contains(&cand) {
                        continue;
                    }
                    let mut br = Vec::new();
                    let mut qb2 = VecDeque::from([cand]);
                    rem_seen.insert(cand);
                    while let Some(u) = qb2.pop_front() {
                        br.push(u);
                        for &v in &adj_ids[&u] {
                            if !seen_b.contains(&v) && rem_seen.insert(v) {
                                qb2.push_back(v);
                            }
                        }
                    }
                    branches.push(br);
                }
                branches.sort_by(|a, b| b.len().cmp(&a.len()));
                let primary_subs: HashSet<&str> = branches[0]
                    .iter()
                    .map(|&i| parts[i].submodel.as_str())
                    .collect();

                for small in branches.iter().skip(1) {
                    if small.len() == 1
                        && matches!(parts[small[0]].part.as_str(), "18654" | "62462" | "3713" | "32123b")
                    {
                        continue;
                    }
                    let same_sub = small
                        .iter()
                        .any(|&i| primary_subs.contains(parts[i].submodel.as_str()));
                    if !same_sub || small.iter().any(|&i| is_rot_part(&parts[i].part)) {
                        continue;
                    }
                    let sample = small
                        .iter()
                        .take(4)
                        .map(|&i| parts[i].part.as_str())
                        .collect::<Vec<_>>()
                        .join(", ");
                    match p.part.as_str() {
                        "3673" | "32556" => {
                            findings.push(Finding {
                                severity: Severity::Error,
                                code: "FRICTIONLESS_PIN_FREE_SPIN",
                                part_idx: Some(p.idx),
                                message: format!(
                                    "Rigid same-submodel assembly ({} pcs: {}) hangs solely on 1 frictionless pin {}",
                                    small.len(),
                                    sample,
                                    part_label(p)
                                ),
                            });
                        }
                        "4274" if small.len() >= 2 => {
                            findings.push(Finding {
                                severity: if strict_rigidity { Severity::Warn } else { Severity::Info },
                                code: "SINGLE_HALF_PIN_STUD_MOUNT",
                                part_idx: Some(p.idx),
                                message: format!(
                                    "Same-submodel assembly ({} pcs: {}) mounts via 1 frictionless 4274 half-pin {}",
                                    small.len(),
                                    sample,
                                    part_label(p)
                                ),
                            });
                        }
                        "2780" | "6558" | "89678" if small.len() >= 6 => {
                            findings.push(Finding {
                                severity: if strict_rigidity { Severity::Warn } else { Severity::Info },
                                code: "SINGLE_PIN_SWIVEL_RISK",
                                part_idx: Some(p.idx),
                                message: format!(
                                    "Large same-submodel assembly ({} pcs: {}) relies on only 1 friction pin {}",
                                    small.len(),
                                    sample,
                                    part_label(p)
                                ),
                            });
                        }
                        _ => {}
                    }
                }
            }
        }
    }

    ConnectionAudit {
        model_name: model_name.to_string(),
        part_count: parts.len(),
        edges,
        constraints,
        verified_pairs,
        findings,
        islands: components,
        joint_counts,
    }
}
