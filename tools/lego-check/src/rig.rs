//! Native Rust declarative kinematic rig evaluator (exact parity with `docs/viewer/ldraw_parser.js`).
//!
//! Parses `rig_*.json`, builds the hierarchical LDraw submodel scene tree, applies
//! rest-preserving submodel reparenting, evaluates all declarative slider terms (including
//! closed-loop mower Pitman, 4-bar hitch linkage, PTO cardan pitch, and engine piston/conrod
//! kinematics), and generates the full DOF sweep pose list.

use std::collections::HashMap;
use std::f64::consts::PI;

use crate::json::JsonValue;
use crate::ldraw::{MpdDoc, PlacedPart};
use crate::math::{Mat3, Vec3};

/// Column-major 4x4 homogeneous transform matrix (exact match to JS `Float32Array(16)`).
#[derive(Clone, Copy, Debug)]
pub struct Mat4(pub [f64; 16]);

impl Mat4 {
    pub const IDENTITY: Mat4 = Mat4([
        1.0, 0.0, 0.0, 0.0, // col 0
        0.0, 1.0, 0.0, 0.0, // col 1
        0.0, 0.0, 1.0, 0.0, // col 2
        0.0, 0.0, 0.0, 1.0, // col 3
    ]);

    #[inline]
    pub fn mul(self, b: Mat4) -> Mat4 {
        let a = self.0;
        let b = b.0;
        let mut out = [0.0; 16];
        for i in 0..4 {
            let b0 = b[i * 4];
            let b1 = b[i * 4 + 1];
            let b2 = b[i * 4 + 2];
            let b3 = b[i * 4 + 3];
            out[i * 4] = a[0] * b0 + a[4] * b1 + a[8] * b2 + a[12] * b3;
            out[i * 4 + 1] = a[1] * b0 + a[5] * b1 + a[9] * b2 + a[13] * b3;
            out[i * 4 + 2] = a[2] * b0 + a[6] * b1 + a[10] * b2 + a[14] * b3;
            out[i * 4 + 3] = a[3] * b0 + a[7] * b1 + a[11] * b2 + a[15] * b3;
        }
        Mat4(out)
    }

    #[inline]
    pub fn from_ldraw(pos: Vec3, rot: Mat3) -> Mat4 {
        let r = rot.0;
        Mat4([
            r[0][0], r[1][0], r[2][0], 0.0,
            r[0][1], r[1][1], r[2][1], 0.0,
            r[0][2], r[1][2], r[2][2], 0.0,
            pos.x, pos.y, pos.z, 1.0,
        ])
    }

    #[inline]
    pub fn to_pos_rot(self) -> (Vec3, Mat3) {
        let m = self.0;
        (
            Vec3::new(m[12], m[13], m[14]),
            Mat3([
                [m[0], m[4], m[8]],
                [m[1], m[5], m[9]],
                [m[2], m[6], m[10]],
            ]),
        )
    }

    #[inline]
    pub fn translate(x: f64, y: f64, z: f64) -> Mat4 {
        Mat4([
            1.0, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            x, y, z, 1.0,
        ])
    }

    #[inline]
    pub fn rot_x(deg: f64) -> Mat4 {
        let r = deg * PI / 180.0;
        let (s, c) = r.sin_cos();
        Mat4([
            1.0, 0.0, 0.0, 0.0,
            0.0, c, s, 0.0,
            0.0, -s, c, 0.0,
            0.0, 0.0, 0.0, 1.0,
        ])
    }

    #[inline]
    pub fn rot_y(deg: f64) -> Mat4 {
        let r = deg * PI / 180.0;
        let (s, c) = r.sin_cos();
        Mat4([
            c, 0.0, -s, 0.0,
            0.0, 1.0, 0.0, 0.0,
            s, 0.0, c, 0.0,
            0.0, 0.0, 0.0, 1.0,
        ])
    }

    #[inline]
    pub fn rot_z(deg: f64) -> Mat4 {
        let r = deg * PI / 180.0;
        let (s, c) = r.sin_cos();
        Mat4([
            c, s, 0.0, 0.0,
            -s, c, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            0.0, 0.0, 0.0, 1.0,
        ])
    }

    /// Invert a rigid column-major 4x4 affine matrix (orthonormal 3x3 rotation + translation).
    #[inline]
    pub fn invert_rigid(self) -> Mat4 {
        let m = self.0;
        let (r00, r01, r02) = (m[0], m[4], m[8]);
        let (r10, r11, r12) = (m[1], m[5], m[9]);
        let (r20, r21, r22) = (m[2], m[6], m[10]);
        let (tx, ty, tz) = (m[12], m[13], m[14]);
        Mat4([
            r00, r01, r02, 0.0,
            r10, r11, r12, 0.0,
            r20, r21, r22, 0.0,
            -(r00 * tx + r10 * ty + r20 * tz),
            -(r01 * tx + r11 * ty + r21 * tz),
            -(r02 * tx + r12 * ty + r22 * tz),
            1.0,
        ])
    }
}

#[derive(Clone, Debug)]
pub struct SliderDef {
    pub id: String,
    pub min: f64,
    pub max: f64,
    pub default: f64,
}

#[derive(Clone, Debug)]
pub struct GateCond {
    pub slider: String,
    pub min: Option<f64>,
    pub max: Option<f64>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum AxisKind {
    Rx,
    Ry,
    Rz,
    Tx,
    Ty,
    Tz,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TermOp {
    Scale,
    Const,
    Sin,
    Cos,
    OneMinusCos,
    ConrodDeg,
    PistonDy,
    MowerCrankDeg,
    MowerPitmanTx,
    MowerPitmanTy,
    MowerPitmanDeg,
    MowerKnifeDx,
    Hitch4BarTop,
    Hitch4BarPitch,
    PtoCardanPitch,
    CrankSliderX,
    CrankSliderDeg,
    Unknown,
}

#[derive(Clone, Debug)]
pub struct TermDef {
    pub axis: AxisKind,
    pub op: TermOp,
    pub slider: Option<String>,
    pub k: f64,
    pub amp: f64,
    pub freq: f64,
    pub phase: f64,
    pub offset: f64,
    pub r: Option<f64>,
    pub l: Option<f64>,
    pub dy0: Option<f64>,
    pub z_front: f64,
    pub z_rear: f64,
    pub gate: Vec<GateCond>,
    pub invert_gate: bool,
}

#[derive(Clone, Debug)]
pub struct BindingDef {
    pub submodel: String,
    pub rot_order_xyz: bool,
    pub pivot: Option<[f64; 3]>,
    pub terms: Vec<TermDef>,
}

#[derive(Clone, Debug)]
pub struct RigDef {
    pub reparent: Vec<(String, String)>,
    pub sliders: Vec<SliderDef>,
    pub bindings: Vec<BindingDef>,
}

impl RigDef {
    pub fn from_json(root: &JsonValue) -> Result<Self, String> {
        let mut reparent = Vec::new();
        if let Some(arr) = root.get("reparent").and_then(|v| v.as_arr()) {
            for item in arr {
                if let (Some(ch), Some(par)) = (
                    item.get("child").and_then(|v| v.as_str()),
                    item.get("parent").and_then(|v| v.as_str()),
                ) {
                    reparent.push((ch.to_string(), par.to_string()));
                }
            }
        }

        let mut sliders = Vec::new();
        if let Some(arr) = root.get("sliders").and_then(|v| v.as_arr()) {
            for item in arr {
                if let Some(id) = item.get("id").and_then(|v| v.as_str()) {
                    sliders.push(SliderDef {
                        id: id.to_string(),
                        min: item.get("min").and_then(|v| v.as_f64()).unwrap_or(0.0),
                        max: item.get("max").and_then(|v| v.as_f64()).unwrap_or(0.0),
                        default: item.get("default").and_then(|v| v.as_f64()).unwrap_or(0.0),
                    });
                }
            }
        }

        let mut bindings = Vec::new();
        if let Some(arr) = root.get("bindings").and_then(|v| v.as_arr()) {
            for b in arr {
                let Some(submodel) = b.get("submodel").and_then(|v| v.as_str()) else {
                    continue;
                };
                let rot_order_xyz = b
                    .get("rotOrder")
                    .and_then(|v| v.as_str())
                    .is_some_and(|s| s == "xyz");
                let pivot = b.get("pivot").and_then(|v| v.as_arr()).and_then(|a| {
                    if a.len() >= 3 {
                        Some([a[0].as_f64()?, a[1].as_f64()?, a[2].as_f64()?])
                    } else {
                        None
                    }
                });
                let mut terms = Vec::new();
                if let Some(tarr) = b.get("terms").and_then(|v| v.as_arr()) {
                    for t in tarr {
                        let axis = match t.get("axis").and_then(|v| v.as_str()).unwrap_or("") {
                            "rx" => AxisKind::Rx,
                            "ry" => AxisKind::Ry,
                            "rz" => AxisKind::Rz,
                            "tx" => AxisKind::Tx,
                            "ty" => AxisKind::Ty,
                            "tz" => AxisKind::Tz,
                            _ => continue,
                        };
                        let op = match t.get("op").and_then(|v| v.as_str()).unwrap_or("scale") {
                            "scale" => TermOp::Scale,
                            "const" => TermOp::Const,
                            "sin" => TermOp::Sin,
                            "cos" => TermOp::Cos,
                            "one_minus_cos" => TermOp::OneMinusCos,
                            "conrod_deg" => TermOp::ConrodDeg,
                            "piston_dy" => TermOp::PistonDy,
                            "mower_crank_deg" => TermOp::MowerCrankDeg,
                            "mower_pitman_tx" => TermOp::MowerPitmanTx,
                            "mower_pitman_ty" => TermOp::MowerPitmanTy,
                            "mower_pitman_deg" => TermOp::MowerPitmanDeg,
                            "mower_knife_dx" => TermOp::MowerKnifeDx,
                            "hitch_4bar_top" => TermOp::Hitch4BarTop,
                            "hitch_4bar_pitch" => TermOp::Hitch4BarPitch,
                            "pto_cardan_pitch" => TermOp::PtoCardanPitch,
                            "crank_slider_x" => TermOp::CrankSliderX,
                            "crank_slider_deg" => TermOp::CrankSliderDeg,
                            _ => TermOp::Unknown,
                        };
                        let mut gate = Vec::new();
                        if let Some(garr) = t.get("gate").and_then(|v| v.as_arr()) {
                            for g in garr {
                                if let Some(gs) = g.get("slider").and_then(|v| v.as_str()) {
                                    gate.push(GateCond {
                                        slider: gs.to_string(),
                                        min: g.get("min").and_then(|v| v.as_f64()),
                                        max: g.get("max").and_then(|v| v.as_f64()),
                                    });
                                }
                            }
                        }
                        terms.push(TermDef {
                            axis,
                            op,
                            slider: t.get("slider").and_then(|v| v.as_str()).map(str::to_string),
                            k: t.get("k").and_then(|v| v.as_f64()).unwrap_or(1.0),
                            amp: t.get("amp").and_then(|v| v.as_f64()).unwrap_or(1.0),
                            freq: t.get("freq").and_then(|v| v.as_f64()).unwrap_or(1.0),
                            phase: t.get("phase").and_then(|v| v.as_f64()).unwrap_or(0.0),
                            offset: t.get("offset").and_then(|v| v.as_f64()).unwrap_or(0.0),
                            r: t.get("r").and_then(|v| v.as_f64()),
                            l: t.get("L").and_then(|v| v.as_f64()),
                            dy0: t.get("dy0").and_then(|v| v.as_f64()),
                            z_front: t.get("zFront").and_then(|v| v.as_f64()).unwrap_or(112.0),
                            z_rear: t.get("zRear").and_then(|v| v.as_f64()).unwrap_or(220.0),
                            gate,
                            invert_gate: t
                                .get("invertGate")
                                .and_then(|v| v.as_bool())
                                .unwrap_or(false),
                        });
                    }
                }
                bindings.push(BindingDef {
                    submodel: submodel.to_string(),
                    rot_order_xyz,
                    pivot,
                    terms,
                });
            }
        }

        Ok(RigDef {
            reparent,
            sliders,
            bindings,
        })
    }

    pub fn defaults(&self) -> HashMap<String, f64> {
        self.sliders
            .iter()
            .map(|s| (s.id.clone(), s.default))
            .collect()
    }
}

struct MowerClosedLoop {
    t_deg: f64,
    tx: f64,
    ty: f64,
    pit_deg: f64,
    knife_dx: f64,
}

fn eval_mower_closed_loop(vals: &HashMap<String, f64>) -> MowerClosedLoop {
    let drive = vals.get("drive_deg").copied().unwrap_or(0.0);
    let clutch = vals.get("mower_clutch").copied().unwrap_or(1.0);
    let fold = vals.get("mower_fold_deg").copied().unwrap_or(0.0);
    let engaged = clutch >= 0.5 && fold <= 10.0;
    let t_deg = if engaged {
        drive * 1.4
    } else {
        (((fold - 10.0) / 55.0) * 90.0).clamp(0.0, 90.0)
    };
    let t = t_deg * PI / 180.0;
    let cx = 20.0 * t.cos();
    let cy = -94.0 + 20.0 * t.sin();
    let a = -fold * PI / 180.0;
    let (sa, ca) = a.sin_cos();
    let (hx, hy, l) = (80.0_f64, -34.0_f64, 120.0_f64);
    let px = hx + 16.0 * sa - cx;
    let py = hy - 16.0 * ca - cy;
    let b = 2.0 * (px * ca + py * sa);
    let c = px * px + py * py - l * l;
    let s = (-b + (b * b - 4.0 * c).max(1e-6).sqrt()) * 0.5;
    let kx = hx + 16.0 * sa + s * ca;
    let ky = hy - 16.0 * ca + s * sa;
    let pit_deg = (ky - cy).atan2(kx - cx) * 180.0 / PI;
    let s0 = (120.0_f64 * 120.0 - 44.0 * 44.0).sqrt() - 60.0;
    let a0 = (44.0_f64 / 120.0).asin() * 180.0 / PI;
    MowerClosedLoop {
        t_deg,
        tx: cx - 20.0,
        ty: cy - (-94.0),
        pit_deg: pit_deg - a0,
        knife_dx: s - s0,
    }
}

fn eval_hitch_4bar(hitch_deg: f64) -> (f64, f64) {
    let h = hitch_deg * PI / 180.0;
    let by = -114.0 - 120.0 * h.sin();
    let bz = 80.0 + 120.0 * h.cos();
    let (dy, dz) = (-174.0_f64, 120.0_f64);
    let vy = by - dy;
    let vz = bz - dz;
    let d = vy.hypot(vz);
    let a = (80.0 * 80.0 - 60.0 * 60.0 + d * d) / (2.0 * d);
    let b = (80.0 * 80.0 - a * a).max(0.0).sqrt();
    let uy = vy / d;
    let uz = vz / d;
    let (c1y, c1z) = (dy + a * uy - b * uz, dz + a * uz + b * uy);
    let (c2y, c2z) = (dy + a * uy + b * uz, dz + a * uz - b * uy);
    let (cy, cz) = if c1y < c2y { (c1y, c1z) } else { (c2y, c2z) };
    let top_alpha = (-(cy - dy)).atan2(cz - dz) * 180.0 / PI;
    let impl_phi = (-(cz - bz)).atan2(-(cy - by)) * 180.0 / PI;
    (top_alpha, impl_phi)
}

fn eval_pto_cardan_pitch(hitch_deg: f64, z_front: f64, z_rear: f64) -> f64 {
    let h = hitch_deg * PI / 180.0;
    let by = -114.0 - 120.0 * h.sin();
    let bz = 80.0 + 120.0 * h.cos();
    let (_, impl_phi) = eval_hitch_4bar(hitch_deg);
    let phi = impl_phi * PI / 180.0;
    let ry = -134.0 - (-114.0);
    let rz = z_rear - 200.0;
    let (sp, cp) = phi.sin_cos();
    let py = by + ry * cp - rz * sp;
    let pz = bz + ry * sp + rz * cp;
    (-(py - (-134.0))).atan2(pz - z_front) * 180.0 / PI
}

fn eval_term(t: &TermDef, vals: &HashMap<String, f64>) -> f64 {
    if !t.gate.is_empty() {
        let mut active = true;
        for g in &t.gate {
            let gv = vals.get(&g.slider).copied().unwrap_or(0.0);
            if let Some(mn) = g.min {
                if gv < mn {
                    active = false;
                }
            }
            if let Some(mx) = g.max {
                if gv > mx {
                    active = false;
                }
            }
        }
        if t.invert_gate {
            active = !active;
        }
        if !active {
            return 0.0;
        }
    }

    if t.op == TermOp::Const {
        return t.amp + t.offset;
    }

    let v = t
        .slider
        .as_deref()
        .and_then(|s| vals.get(s).copied())
        .unwrap_or(0.0);
    let rad = (v * t.freq + t.phase) * PI / 180.0;

    match t.op {
        TermOp::Scale => v * t.k + t.offset,
        TermOp::Const => t.amp + t.offset,
        TermOp::Sin => rad.sin() * t.amp + t.offset,
        TermOp::Cos => rad.cos() * t.amp + t.offset,
        TermOp::OneMinusCos => (1.0 - rad.cos()) * t.amp + t.offset,
        TermOp::ConrodDeg => {
            let r = t.r.unwrap_or(10.0);
            let l = t.l.unwrap_or(40.0);
            let px = -r * rad.cos();
            (-px / l).clamp(-0.9999, 0.9999).asin() * 180.0 / PI + t.offset
        }
        TermOp::PistonDy => {
            let r = t.r.unwrap_or(10.0);
            let l = t.l.unwrap_or(40.0);
            let px = -r * rad.cos();
            let py = -r * rad.sin();
            let p_rad = t.phase * PI / 180.0;
            let py0 = -r * p_rad.sin();
            (py - (l * l - px * px).max(1e-6).sqrt()) - (py0 - l) + t.offset
        }
        TermOp::MowerCrankDeg => eval_mower_closed_loop(vals).t_deg,
        TermOp::MowerPitmanTx => eval_mower_closed_loop(vals).tx,
        TermOp::MowerPitmanTy => eval_mower_closed_loop(vals).ty,
        TermOp::MowerPitmanDeg => eval_mower_closed_loop(vals).pit_deg,
        TermOp::MowerKnifeDx => eval_mower_closed_loop(vals).knife_dx,
        TermOp::Hitch4BarTop => {
            let hd = vals
                .get(t.slider.as_deref().unwrap_or("hitch_deg"))
                .copied()
                .unwrap_or(0.0);
            eval_hitch_4bar(hd).0
        }
        TermOp::Hitch4BarPitch => {
            let hd = vals
                .get(t.slider.as_deref().unwrap_or("hitch_deg"))
                .copied()
                .unwrap_or(0.0);
            eval_hitch_4bar(hd).1
        }
        TermOp::PtoCardanPitch => {
            let hd = vals
                .get(t.slider.as_deref().unwrap_or("hitch_deg"))
                .copied()
                .unwrap_or(0.0);
            eval_pto_cardan_pitch(hd, t.z_front, t.z_rear) * t.k
        }
        TermOp::CrankSliderX => {
            let r = t.r.unwrap_or(20.0);
            let l = t.l.unwrap_or(120.0);
            let dy0 = t.dy0.unwrap_or(44.0);
            let dy = dy0 - r * rad.sin();
            let dx = (l * l - dy * dy).max(1e-6).sqrt();
            let dx0 = (l * l - dy0 * dy0).max(1e-6).sqrt();
            r * rad.cos() + dx - (r + dx0) + t.offset
        }
        TermOp::CrankSliderDeg => {
            let r = t.r.unwrap_or(20.0);
            let l = t.l.unwrap_or(120.0);
            let dy0 = t.dy0.unwrap_or(44.0);
            let dy = dy0 - r * rad.sin();
            let a = (dy / l).clamp(-0.9999, 0.9999).asin();
            let a0 = (dy0 / l).clamp(-0.9999, 0.9999).asin();
            (a - a0) * 180.0 / PI + t.offset
        }
        TermOp::Unknown => 0.0,
    }
}

#[derive(Clone, Debug)]
struct LeafPart {
    index: usize,
    part_id: String,
    color: i32,
    comment: String,
    local_mat: Mat4,
}

#[derive(Clone, Debug)]
struct SceneNode {
    name: String,
    parent: Option<usize>,
    base_local_mat: Mat4,
    parts: Vec<LeafPart>,
    children: Vec<usize>,
}

/// Hierarchical scene tree built from an `MpdDoc` with rig reparenting applied.
#[derive(Clone, Debug)]
pub struct RigScene {
    nodes: Vec<SceneNode>,
    leaf_count: usize,
}

impl RigScene {
    pub fn from_mpd(doc: &MpdDoc) -> Self {
        let mut scene = RigScene {
            nodes: Vec::new(),
            leaf_count: 0,
        };
        let root_name = doc.root_name.clone();
        scene.build_node(doc, &root_name, None, Mat4::IDENTITY, 7, 0);
        scene
    }

    fn build_node(
        &mut self,
        doc: &MpdDoc,
        file_key: &str,
        parent: Option<usize>,
        local_mat: Mat4,
        inherited_color: i32,
        depth: usize,
    ) -> usize {
        let stem = file_key
            .trim_end_matches(".ldr")
            .trim_end_matches(".mpd")
            .to_string();
        let node_id = self.nodes.len();
        self.nodes.push(SceneNode {
            name: stem,
            parent,
            base_local_mat: local_mat,
            parts: Vec::new(),
            children: Vec::new(),
        });
        if let Some(p) = parent {
            self.nodes[p].children.push(node_id);
        }
        if depth > 20 {
            return node_id;
        }
        let Some(entries) = doc.blocks.get(file_key) else {
            return node_id;
        };
        for e in entries {
            let eff_color = if e.color == 16 {
                inherited_color
            } else {
                e.color
            };
            let m = Mat4::from_ldraw(e.pos, e.rot);
            if doc.blocks.contains_key(&e.target) {
                self.build_node(doc, &e.target, Some(node_id), m, eff_color, depth + 1);
            } else {
                let part_id = e
                    .target
                    .trim_end_matches(".dat")
                    .rsplit('/')
                    .next()
                    .unwrap_or(&e.target)
                    .to_string();
                let idx = self.leaf_count;
                self.leaf_count += 1;
                self.nodes[node_id].parts.push(LeafPart {
                    index: idx,
                    part_id,
                    color: eff_color,
                    comment: e.comment.clone(),
                    local_mat: m,
                });
            }
        }
        node_id
    }

    fn compute_rest_world_mats(&self) -> Vec<Mat4> {
        let mut world = vec![Mat4::IDENTITY; self.nodes.len()];
        fn dfs(nodes: &[SceneNode], id: usize, parent_m: Mat4, world: &mut [Mat4]) {
            let cur = parent_m.mul(nodes[id].base_local_mat);
            world[id] = cur;
            for &ch in &nodes[id].children {
                dfs(nodes, ch, cur, world);
            }
        }
        if !self.nodes.is_empty() {
            dfs(&self.nodes, 0, Mat4::IDENTITY, &mut world);
        }
        world
    }

    /// Apply rest-preserving reparenting rules from `rig.reparent` (exact match to `ldraw_parser.js`).
    pub fn apply_reparenting(&mut self, rig: &RigDef) {
        if rig.reparent.is_empty() || self.nodes.is_empty() {
            return;
        }
        let world = self.compute_rest_world_mats();
        let mut first_by_name: HashMap<String, usize> = HashMap::new();
        for (i, n) in self.nodes.iter().enumerate() {
            first_by_name.entry(n.name.clone()).or_insert(i);
        }
        for (child_name, parent_name) in &rig.reparent {
            let (Some(&child_id), Some(&new_parent_id)) =
                (first_by_name.get(child_name), first_by_name.get(parent_name))
            else {
                continue;
            };
            if self.nodes[child_id].parent == Some(new_parent_id) {
                continue;
            }
            if let Some(old_p) = self.nodes[child_id].parent {
                self.nodes[old_p].children.retain(|&c| c != child_id);
            }
            let inv_p = world[new_parent_id].invert_rigid();
            self.nodes[child_id].base_local_mat = inv_p.mul(world[child_id]);
            self.nodes[child_id].parent = Some(new_parent_id);
            self.nodes[new_parent_id].children.push(child_id);
        }
    }

    /// Evaluate a posed snapshot of all leaf parts (preserving exact leaf index ordering!).
    pub fn eval_pose(&self, rig: &RigDef, overrides: &HashMap<String, f64>) -> Vec<PlacedPart> {
        let mut vals = rig.defaults();
        for (k, &v) in overrides {
            vals.insert(k.clone(), v);
        }

        // Compute per-submodel binding delta transforms
        struct Delta {
            tm: Option<Mat4>,
            rm: Option<Mat4>,
            pivot: Option<[f64; 3]>,
        }
        let mut deltas: HashMap<&str, Delta> = HashMap::with_capacity(rig.bindings.len());
        for b in &rig.bindings {
            let (mut rx, mut ry, mut rz) = (0.0, 0.0, 0.0);
            let (mut tx, mut ty, mut tz) = (0.0, 0.0, 0.0);
            for t in &b.terms {
                let val = eval_term(t, &vals);
                match t.axis {
                    AxisKind::Rx => rx += val,
                    AxisKind::Ry => ry += val,
                    AxisKind::Rz => rz += val,
                    AxisKind::Tx => tx += val,
                    AxisKind::Ty => ty += val,
                    AxisKind::Tz => tz += val,
                }
            }
            let tm = if tx != 0.0 || ty != 0.0 || tz != 0.0 {
                Some(Mat4::translate(tx, ty, tz))
            } else {
                None
            };
            let rm = if rx != 0.0 || ry != 0.0 || rz != 0.0 {
                let mut m = Mat4::IDENTITY;
                if b.rot_order_xyz {
                    if rx != 0.0 {
                        m = m.mul(Mat4::rot_x(rx));
                    }
                    if ry != 0.0 {
                        m = m.mul(Mat4::rot_y(ry));
                    }
                    if rz != 0.0 {
                        m = m.mul(Mat4::rot_z(rz));
                    }
                } else {
                    if rz != 0.0 {
                        m = m.mul(Mat4::rot_z(rz));
                    }
                    if ry != 0.0 {
                        m = m.mul(Mat4::rot_y(ry));
                    }
                    if rx != 0.0 {
                        m = m.mul(Mat4::rot_x(rx));
                    }
                }
                Some(m)
            } else {
                None
            };
            deltas.insert(
                b.submodel.as_str(),
                Delta {
                    tm,
                    rm,
                    pivot: b.pivot,
                },
            );
        }

        let mut slots: Vec<Option<PlacedPart>> = vec![None; self.leaf_count];

        fn walk(
            nodes: &[SceneNode],
            id: usize,
            parent_m: Mat4,
            deltas: &HashMap<&str, Delta>,
            slots: &mut [Option<PlacedPart>],
        ) {
            let node = &nodes[id];
            let mut local_m = node.base_local_mat;
            if let Some(bind) = deltas.get(node.name.as_str()) {
                if let (Some(rm), Some([px, py, pz])) = (bind.rm, bind.pivot) {
                    let piv_rot = Mat4::translate(px, py, pz)
                        .mul(rm.mul(Mat4::translate(-px, -py, -pz)));
                    local_m = piv_rot.mul(local_m);
                } else if let Some(rm) = bind.rm {
                    local_m = local_m.mul(rm);
                }
                if let Some(tm) = bind.tm {
                    local_m = tm.mul(local_m);
                }
            }
            let cur = parent_m.mul(local_m);
            for lp in &node.parts {
                let m = cur.mul(lp.local_mat);
                let (pos, rot) = m.to_pos_rot();
                slots[lp.index] = Some(PlacedPart {
                    idx: lp.index,
                    submodel: node.name.clone(),
                    part: lp.part_id.clone(),
                    color: lp.color,
                    pos,
                    rot,
                    comment: lp.comment.clone(),
                });
            }
            for &ch in &node.children {
                walk(nodes, ch, cur, deltas, slots);
            }
        }

        if !self.nodes.is_empty() {
            walk(&self.nodes, 0, Mat4::IDENTITY, &deltas, &mut slots);
        }
        slots.into_iter().flatten().collect()
    }
}

fn fmt_val(v: f64) -> String {
    if (v - v.round()).abs() < 1e-9 {
        format!("{}", v.round() as i64)
    } else {
        let s = format!("{:.6}", v);
        s.trim_end_matches('0').trim_end_matches('.').to_string()
    }
}

/// Generate the exact comprehensive single-DOF + combined stress pose sweep matching
/// `build_dof_sweep_poses()` in `lib/validate_connections.py`.
pub fn build_dof_sweep_poses(
    rig: &RigDef,
    only_dofs: Option<&[String]>,
) -> Vec<(String, HashMap<String, f64>)> {
    let slider_map: HashMap<&str, &SliderDef> =
        rig.sliders.iter().map(|s| (s.id.as_str(), s)).collect();
    let mut poses: Vec<(String, HashMap<String, f64>)> = vec![("default".to_string(), HashMap::new())];

    for s in &rig.sliders {
        if let Some(only) = only_dofs {
            if !only.iter().any(|o| o == &s.id) {
                continue;
            }
        }
        let (mn, mx) = (s.min, s.max);
        let samples: Vec<f64> = match s.id.as_str() {
            "drive_deg" => vec![32.0, 64.0, 96.0, 128.6, 142.9, 161.0, 193.0, 225.0, 270.0],
            "steer_deg" => vec![mn, mn * 0.5, mx * 0.5, mx],
            "mower_clutch" => vec![0.0, 1.0],
            "mower_fold_deg" => vec![0.0, 25.0, 45.0, 54.0, 58.0, 60.0, 62.0, mx],
            "hitch_deg" => vec![mn, mx * 0.5, mx],
            "hood_open_deg" => vec![mx * 0.5, mx],
            "plow_flip_deg" => vec![45.0, 90.0, 135.0, 180.0],
            "trailer_tip_deg" => vec![20.0, mx],
            _ => vec![mn, (mn + mx) * 0.5, mx],
        };
        for val in samples {
            if (val - s.default).abs() < 1e-6 {
                continue;
            }
            let mut ov = HashMap::new();
            ov.insert(s.id.clone(), val);
            if s.id == "drive_deg"
                && slider_map.contains_key("mower_fold_deg")
                && slider_map.contains_key("mower_clutch")
            {
                ov.insert("mower_fold_deg".to_string(), 0.0);
                ov.insert("mower_clutch".to_string(), 1.0);
            }
            if s.id == "plow_flip_deg" {
                if let Some(hs) = slider_map.get("hitch_deg") {
                    ov.insert("hitch_deg".to_string(), hs.max);
                }
            }
            poses.push((format!("{}={}", s.id, fmt_val(val)), ov));
        }
    }

    if only_dofs.is_none() {
        let mut combo: HashMap<String, f64> = HashMap::new();
        if let Some(s) = slider_map.get("steer_deg") {
            combo.insert("steer_deg".to_string(), s.max);
        }
        if slider_map.contains_key("drive_deg") {
            combo.insert("drive_deg".to_string(), 128.6);
        }
        if let Some(s) = slider_map.get("mower_fold_deg") {
            combo.insert("mower_fold_deg".to_string(), s.max);
        }
        if let Some(s) = slider_map.get("hitch_deg") {
            combo.insert("hitch_deg".to_string(), s.max);
        }
        if let Some(s) = slider_map.get("hood_open_deg") {
            combo.insert("hood_open_deg".to_string(), s.max);
        }
        if slider_map.contains_key("plow_flip_deg") {
            combo.insert("plow_flip_deg".to_string(), 90.0);
        }
        if let Some(s) = slider_map.get("trailer_tip_deg") {
            combo.insert("trailer_tip_deg".to_string(), s.max);
        }
        if !combo.is_empty() {
            poses.push(("combo_all_max".to_string(), combo.clone()));
            let mut combo_left = combo;
            if let Some(s) = slider_map.get("steer_deg") {
                combo_left.insert("steer_deg".to_string(), s.min);
            }
            if slider_map.contains_key("mower_fold_deg") && slider_map.contains_key("mower_clutch")
            {
                combo_left.insert("mower_fold_deg".to_string(), 0.0);
                combo_left.insert("mower_clutch".to_string(), 1.0);
                combo_left.insert("drive_deg".to_string(), 128.6);
            }
            poses.push(("combo_cut_left".to_string(), combo_left));
        }
    }

    poses
}
