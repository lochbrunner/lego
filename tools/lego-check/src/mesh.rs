//! Native LMSH v1 binary mesh loader, eroded 3D triangle-triangle collision auditor,
//! and cel-shaded edge-lined PPM software renderer (exact parity with `tools/lego_inspector.cpp`).

use std::collections::{HashMap, HashSet};
use std::fs;
use std::io::Write;
use std::path::Path;
use std::thread;

use crate::ldraw::PlacedPart;

#[derive(Clone, Copy, Debug, Default)]
pub struct Vec3f {
    pub x: f32,
    pub y: f32,
    pub z: f32,
}

impl Vec3f {
    #[inline]
    pub const fn new(x: f32, y: f32, z: f32) -> Self {
        Self { x, y, z }
    }
    #[inline]
    pub fn add(self, o: Self) -> Self {
        Self::new(self.x + o.x, self.y + o.y, self.z + o.z)
    }
    #[inline]
    pub fn sub(self, o: Self) -> Self {
        Self::new(self.x - o.x, self.y - o.y, self.z - o.z)
    }
    #[inline]
    pub fn scale(self, s: f32) -> Self {
        Self::new(self.x * s, self.y * s, self.z * s)
    }
    #[inline]
    pub fn dot(self, o: Self) -> f32 {
        self.x * o.x + self.y * o.y + self.z * o.z
    }
    #[inline]
    pub fn cross(self, o: Self) -> Self {
        Self::new(
            self.y * o.z - self.z * o.y,
            self.z * o.x - self.x * o.z,
            self.x * o.y - self.y * o.x,
        )
    }
    #[inline]
    pub fn normalize(self) -> Self {
        let l = self.dot(self).sqrt();
        if l > 1e-8 {
            self.scale(1.0 / l)
        } else {
            Self::new(0.0, 1.0, 0.0)
        }
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Aabb {
    pub mn: Vec3f,
    pub mx: Vec3f,
}

impl Aabb {
    #[inline]
    pub fn empty() -> Self {
        Self {
            mn: Vec3f::new(1e30, 1e30, 1e30),
            mx: Vec3f::new(-1e30, -1e30, -1e30),
        }
    }
    #[inline]
    pub fn expand(&mut self, p: Vec3f) {
        if p.x < self.mn.x { self.mn.x = p.x; }
        if p.y < self.mn.y { self.mn.y = p.y; }
        if p.z < self.mn.z { self.mn.z = p.z; }
        if p.x > self.mx.x { self.mx.x = p.x; }
        if p.y > self.mx.y { self.mx.y = p.y; }
        if p.z > self.mx.z { self.mx.z = p.z; }
    }
    #[inline]
    pub fn expand_box(&mut self, o: &Aabb) {
        self.expand(o.mn);
        self.expand(o.mx);
    }
    #[inline]
    pub fn overlaps(&self, o: &Aabb) -> bool {
        self.mn.x <= o.mx.x
            && self.mx.x >= o.mn.x
            && self.mn.y <= o.mx.y
            && self.mx.y >= o.mn.y
            && self.mn.z <= o.mx.z
            && self.mx.z >= o.mn.z
    }
}

#[derive(Clone, Debug)]
pub struct Mesh {
    pub pos: Vec<Vec3f>,
    pub idx: Vec<u32>,
    pub edges: Vec<Vec3f>,
}

/// Decode an LMSH v1 binary part mesh (exact parity with `tools/lego_inspector.cpp`).
pub fn load_lmsh(path: &Path) -> Option<Mesh> {
    let buf = fs::read(path).ok()?;
    if buf.len() < 48 {
        return None;
    }
    let rd_u32 = |off: usize| u32::from_le_bytes(buf[off..off + 4].try_into().unwrap());
    let rd_f32 = |off: usize| f32::from_le_bytes(buf[off..off + 4].try_into().unwrap());
    let rd_u16 = |off: usize| u16::from_le_bytes(buf[off..off + 2].try_into().unwrap());

    if rd_u32(0) != 0x4853_4D4C {
        return None;
    }
    let flags = rd_u32(4);
    let use_u32 = (flags & 1) != 0;
    let vc = rd_u32(8) as usize;
    let ic = rd_u32(12) as usize;
    let ec = rd_u32(16) as usize;
    let pc = rd_u32(20) as usize;
    let min_x = rd_f32(24);
    let min_y = rd_f32(28);
    let min_z = rd_f32(32);
    let max_x = rd_f32(36);
    let max_y = rd_f32(40);
    let max_z = rd_f32(44);
    let sx = (max_x - min_x) / 65535.0;
    let sy = (max_y - min_y) / 65535.0;
    let sz = (max_z - min_z) / 65535.0;

    let mut off = 48 + pc * 4;
    if off + vc * 12 > buf.len() {
        return None;
    }
    let mut pos = Vec::with_capacity(vc);
    for _ in 0..vc {
        let qx = rd_u16(off) as f32;
        let qy = rd_u16(off + 2) as f32;
        let qz = rd_u16(off + 4) as f32;
        off += 12;
        pos.push(Vec3f::new(min_x + qx * sx, min_y + qy * sy, min_z + qz * sz));
    }

    let mut idx = Vec::with_capacity(ic);
    if use_u32 {
        if off + ic * 4 > buf.len() {
            return None;
        }
        for i in 0..ic {
            idx.push(rd_u32(off + i * 4));
        }
        off += ic * 4;
    } else {
        if off + ic * 2 > buf.len() {
            return None;
        }
        for i in 0..ic {
            idx.push(rd_u16(off + i * 2) as u32);
        }
        off += ic * 2 + if (ic & 1) != 0 { 2 } else { 0 };
    }

    let mut edges = Vec::with_capacity(ec * 2);
    if off + ec * 12 <= buf.len() {
        for _ in 0..ec {
            let ax = min_x + rd_u16(off) as f32 * sx;
            let ay = min_y + rd_u16(off + 2) as f32 * sy;
            let az = min_z + rd_u16(off + 4) as f32 * sz;
            let bx = min_x + rd_u16(off + 6) as f32 * sx;
            let by = min_y + rd_u16(off + 8) as f32 * sy;
            let bz = min_z + rd_u16(off + 10) as f32 * sz;
            off += 12;
            edges.push(Vec3f::new(ax, ay, az));
            edges.push(Vec3f::new(bx, by, bz));
        }
    }

    Some(Mesh { pos, idx, edges })
}

/// Immutable mesh cache loaded once per run and shared read-only across all parallel pose threads!
pub struct MeshDb {
    pub meshes: HashMap<String, Mesh>,
}

impl MeshDb {
    pub fn load_for_parts(parts_dir: &Path, part_ids: impl IntoIterator<Item = String>) -> Self {
        let mut meshes = HashMap::new();
        for pid in part_ids {
            if meshes.contains_key(&pid) {
                continue;
            }
            let p = parts_dir.join(format!("{}.bin", pid));
            if let Some(m) = load_lmsh(&p) {
                meshes.insert(pid, m);
            }
        }
        Self { meshes }
    }
}

#[derive(Clone, Copy)]
struct Tri {
    a: Vec3f,
    b: Vec3f,
    c: Vec3f,
    box_: Aabb,
}

#[derive(Clone, Copy)]
struct TriChunk {
    box_: Aabb,
    start: usize,
    end: usize,
}

struct ErodedInst {
    box_: Aabb,
    tris: Vec<Tri>,
    chunks: Vec<TriChunk>,
}

#[inline]
fn xform_pt_f32(m: &[f32; 16], p: Vec3f) -> Vec3f {
    Vec3f::new(
        m[0] * p.x + m[4] * p.y + m[8] * p.z + m[12],
        m[1] * p.x + m[5] * p.y + m[9] * p.z + m[13],
        m[2] * p.x + m[6] * p.y + m[10] * p.z + m[14],
    )
}

#[inline]
fn placed_to_col_mat_f32(p: &PlacedPart) -> [f32; 16] {
    let r = p.rot.0;
    [
        r[0][0] as f32, r[1][0] as f32, r[2][0] as f32, 0.0,
        r[0][1] as f32, r[1][1] as f32, r[2][1] as f32, 0.0,
        r[0][2] as f32, r[1][2] as f32, r[2][2] as f32, 0.0,
        p.pos.x as f32, p.pos.y as f32, p.pos.z as f32, 1.0,
    ]
}

fn build_eroded_inst(mesh: &Mesh, m: &[f32; 16], inset_ldu: f32) -> ErodedInst {
    let mut wpos = Vec::with_capacity(mesh.pos.len());
    let mut raw_box = Aabb::empty();
    for &lp in &mesh.pos {
        let wp = xform_pt_f32(m, lp);
        raw_box.expand(wp);
        wpos.push(wp);
    }
    let center = raw_box.mn.add(raw_box.mx).scale(0.5);
    let rx = (raw_box.mx.x - raw_box.mn.x) * 0.5;
    let ry = (raw_box.mx.y - raw_box.mn.y) * 0.5;
    let rz = (raw_box.mx.z - raw_box.mn.z) * 0.5;
    let eff_inset = inset_ldu.min(0.35 * rx.min(ry).min(rz));

    let tri_cap = mesh.idx.len() / 3;
    let mut tris = Vec::with_capacity(tri_cap);
    let mut eroded_box = Aabb::empty();

    let mut k = 0;
    while k + 2 < mesh.idx.len() {
        let p0 = wpos[mesh.idx[k] as usize];
        let p1 = wpos[mesh.idx[k + 1] as usize];
        let p2 = wpos[mesh.idx[k + 2] as usize];
        k += 3;

        let mut fn_ = p1.sub(p0).cross(p2.sub(p0)).normalize();
        let tc = p0.add(p1).add(p2).scale(1.0 / 3.0);
        if fn_.dot(tc.sub(center)) < 0.0 {
            fn_ = fn_.scale(-1.0);
        }
        let shift = fn_.scale(eff_inset);
        let mut q0 = p0.sub(shift);
        let mut q1 = p1.sub(shift);
        let mut q2 = p2.sub(shift);
        let qc = q0.add(q1).add(q2).scale(1.0 / 3.0);
        q0 = q0.add(qc.sub(q0).scale(0.04));
        q1 = q1.add(qc.sub(q1).scale(0.04));
        q2 = q2.add(qc.sub(q2).scale(0.04));

        let mut tb = Aabb::empty();
        tb.expand(q0);
        tb.expand(q1);
        tb.expand(q2);
        eroded_box.expand_box(&tb);
        tris.push(Tri { a: q0, b: q1, c: q2, box_: tb });
    }

    // Group into contiguous 8-triangle AABB chunks for fast hierarchical rejection!
    const CHUNK_SZ: usize = 8;
    let mut chunks = Vec::with_capacity((tris.len() + CHUNK_SZ - 1) / CHUNK_SZ);
    let mut start = 0;
    while start < tris.len() {
        let end = (start + CHUNK_SZ).min(tris.len());
        let mut cb = Aabb::empty();
        for t in &tris[start..end] {
            cb.expand_box(&t.box_);
        }
        chunks.push(TriChunk { box_: cb, start, end });
        start = end;
    }

    ErodedInst {
        box_: eroded_box,
        tris,
        chunks,
    }
}

/// Segment vs triangle strict interior intersection (exact parity with `tools/lego_inspector.cpp`).
#[inline]
fn seg_tri_intersect(p0: Vec3f, p1: Vec3f, v0: Vec3f, v1: Vec3f, v2: Vec3f) -> Option<Vec3f> {
    let dir = p1.sub(p0);
    let e1 = v1.sub(v0);
    let e2 = v2.sub(v0);
    let h = dir.cross(e2);
    let a = e1.dot(h);
    if a.abs() < 1e-6 {
        return None;
    }
    let f = 1.0 / a;
    let s = p0.sub(v0);
    let u = f * s.dot(h);
    if u <= 1e-4 || u >= 1.0 - 1e-4 {
        return None;
    }
    let q = s.cross(e1);
    let v = f * dir.dot(q);
    if v <= 1e-4 || u + v >= 1.0 - 1e-4 {
        return None;
    }
    let t = f * e2.dot(q);
    if t <= 1e-4 || t >= 1.0 - 1e-4 {
        return None;
    }
    Some(p0.add(dir.scale(t)))
}

#[inline]
fn tri_tri_intersect(t1: &Tri, t2: &Tri) -> Option<Vec3f> {
    if !t1.box_.overlaps(&t2.box_) {
        return None;
    }
    seg_tri_intersect(t1.a, t1.b, t2.a, t2.b, t2.c)
        .or_else(|| seg_tri_intersect(t1.b, t1.c, t2.a, t2.b, t2.c))
        .or_else(|| seg_tri_intersect(t1.c, t1.a, t2.a, t2.b, t2.c))
        .or_else(|| seg_tri_intersect(t2.a, t2.b, t1.a, t1.b, t1.c))
        .or_else(|| seg_tri_intersect(t2.b, t2.c, t1.a, t1.b, t1.c))
        .or_else(|| seg_tri_intersect(t2.c, t2.a, t1.a, t1.b, t1.c))
}

fn count_eroded_pair_hits(a: &ErodedInst, b: &ErodedInst, min_tris: usize) -> Option<(usize, Vec3f)> {
    if a.tris.is_empty() || b.tris.is_empty() || !a.box_.overlaps(&b.box_) {
        return None;
    }
    let mut cnt = 0usize;
    let mut sum = Vec3f::default();
    'outer: for c1 in &a.chunks {
        if !c1.box_.overlaps(&b.box_) {
            continue;
        }
        for c2 in &b.chunks {
            if !c1.box_.overlaps(&c2.box_) {
                continue;
            }
            for t1 in &a.tris[c1.start..c1.end] {
                if !t1.box_.overlaps(&c2.box_) {
                    continue;
                }
                for t2 in &b.tris[c2.start..c2.end] {
                    if let Some(hp) = tri_tri_intersect(t1, t2) {
                        cnt += 1;
                        sum = sum.add(hp);
                        if cnt >= 120 {
                            break 'outer;
                        }
                    }
                }
            }
        }
    }
    if cnt >= min_tris {
        Some((cnt, sum.scale(1.0 / cnt as f32)))
    } else {
        None
    }
}

/// Exact parity with `_is_expected_mech_mate()` in `lib/validate_connections.py`.
pub fn is_expected_mech_mate(a_sub: &str, a_part: &str, b_sub: &str, b_part: &str) -> bool {
    let (p0, p1) = if a_part <= b_part {
        (a_part, b_part)
    } else {
        (b_part, a_part)
    };
    if a_sub == b_sub
        && matches!(
            (p0, p1),
            ("15038", "23798")
                | ("32019", "86652")
                | ("56145", "70695")
                | ("42610", "61254")
                | ("3483", "42610")
        )
    {
        return true;
    }
    if matches!(
        (p0, p1),
        ("18947", "18948")
            | ("18946", "18947")
            | ("18947", "6641")
            | ("18946", "18948")
            | ("2850b", "2851")
            | ("2851", "2852")
            | ("2852", "2853a")
    ) {
        return true;
    }
    let is_gear = |p: &str| {
        matches!(
            p,
            "32270" | "32269" | "62821" | "6589" | "94925" | "18946" | "3648b" | "27938"
        )
    };
    is_gear(a_part) && is_gear(b_part)
}

#[derive(Clone, Debug)]
pub struct ClashHit {
    pub tris: usize,
    pub a_desc: String,
    pub b_desc: String,
    pub pt: Vec3f,
}

/// Run exact 3D eroded triangle-mesh collision detection across `parts`, skipping verified legal
/// LEGO joints (`verified_pairs`) and intentional sliding/meshing mates BEFORE running triangle tests.
pub fn collide_parts(
    parts: &[PlacedPart],
    meshes: &MeshDb,
    verified_pairs: &HashSet<(usize, usize)>,
    inset: f32,
    min_tris: usize,
) -> Vec<ClashHit> {
    let n = parts.len();
    let eroded: Vec<Option<ErodedInst>> = parts
        .iter()
        .map(|p| {
            meshes
                .meshes
                .get(&p.part)
                .map(|m| build_eroded_inst(m, &placed_to_col_mat_f32(p), inset))
        })
        .collect();

    let mut hits = Vec::new();
    for i in 0..n {
        let Some(ea) = &eroded[i] else { continue };
        let pa = &parts[i];
        for j in (i + 1)..n {
            let Some(eb) = &eroded[j] else { continue };
            if !ea.box_.overlaps(&eb.box_) {
                continue;
            }
            let pb = &parts[j];
            let key = (pa.idx.min(pb.idx), pa.idx.max(pb.idx));
            if verified_pairs.contains(&key) {
                continue;
            }
            if is_expected_mech_mate(&pa.submodel, &pa.part, &pb.submodel, &pb.part) {
                continue;
            }
            if let Some((cnt, avg)) = count_eroded_pair_hits(ea, eb, min_tris) {
                hits.push(ClashHit {
                    tris: cnt,
                    a_desc: format!("{}:{}(#{}|{})", pa.submodel, pa.part, pa.idx, pa.comment),
                    b_desc: format!("{}:{}(#{}|{})", pb.submodel, pb.part, pb.idx, pb.comment),
                    pt: avg,
                });
            }
        }
    }
    hits.sort_by(|a, b| b.tris.cmp(&a.tris));
    hits
}

pub struct RenderCam {
    pub out_ppm: String,
    pub w: usize,
    pub h: usize,
    pub eye: Vec3f,
    pub target: Vec3f,
    pub fov_deg: f32,
}

pub struct SceneInst {
    pub part_id: String,
    pub submodel: String,
    pub comment: String,
    pub rgb: [u8; 3],
    pub mat: [f32; 16],
}

/// Cel-shaded + LDraw edge-lined software renderer writing binary P6 PPM
/// (exact visual parity with `tools/lego_inspector.cpp`).
pub fn render_scene_ppm(cam: &RenderCam, insts: &[SceneInst], meshes: &MeshDb) -> Result<(), String> {
    let (w, h) = (cam.w, cam.h);
    let mut rgb = vec![245u8; w * h * 3];
    let mut zbuf = vec![1e30f32; w * h];

    // Subtle studio gradient background
    for y in 0..h {
        let t = y as f32 / h as f32;
        let bg = (248.0 - 22.0 * t) as u8;
        let bg_b = (bg as u16 + 4).min(255) as u8;
        for x in 0..w {
            let p = (y * w + x) * 3;
            rgb[p] = bg;
            rgb[p + 1] = bg;
            rgb[p + 2] = bg_b;
        }
    }

    let fwd = cam.target.sub(cam.eye).normalize();
    let mut up_hint = Vec3f::new(0.0, -1.0, 0.0);
    if fwd.dot(up_hint).abs() > 0.98 {
        up_hint = Vec3f::new(0.0, 0.0, -1.0);
    }
    let right = fwd.cross(up_hint).normalize();
    let up = right.cross(fwd);

    let aspect = w as f32 / h as f32;
    let tan_half = (cam.fov_deg * 0.5 * std::f32::consts::PI / 180.0).tan();
    let fx = (0.5 * w as f32) / (tan_half * aspect);
    let fy = (0.5 * h as f32) / tan_half;

    let project = |pw: Vec3f| -> Option<(f32, f32, f32)> {
        let d = pw.sub(cam.eye);
        let depth = d.dot(fwd);
        if depth <= 1.0 {
            return None;
        }
        let vx = d.dot(right);
        let vy = d.dot(up);
        Some((0.5 * w as f32 + (vx / depth) * fx, 0.5 * h as f32 - (vy / depth) * fy, depth))
    };

    let light1 = Vec3f::new(-0.55, -0.75, -0.45).normalize();
    let light2 = Vec3f::new(0.65, -0.45, 0.55).normalize();

    for inst in insts {
        let Some(m) = meshes.meshes.get(&inst.part_id) else {
            continue;
        };
        let (br, bg, bb) = (inst.rgb[0] as f32, inst.rgb[1] as f32, inst.rgb[2] as f32);

        let mut i = 0;
        while i + 2 < m.idx.len() {
            let p0 = xform_pt_f32(&inst.mat, m.pos[m.idx[i] as usize]);
            let p1 = xform_pt_f32(&inst.mat, m.pos[m.idx[i + 1] as usize]);
            let p2 = xform_pt_f32(&inst.mat, m.pos[m.idx[i + 2] as usize]);
            i += 3;

            let (Some((x0, y0, z0)), Some((x1, y1, z1)), Some((x2, y2, z2))) =
                (project(p0), project(p1), project(p2))
            else {
                continue;
            };

            let minx = (x0.min(x1).min(x2).floor() as isize).max(0) as usize;
            let maxx = (x0.max(x1).max(x2).ceil() as isize).min(w as isize - 1);
            let miny = (y0.min(y1).min(y2).floor() as isize).max(0) as usize;
            let maxy = (y0.max(y1).max(y2).ceil() as isize).min(h as isize - 1);
            if (minx as isize) > maxx || (miny as isize) > maxy {
                continue;
            }
            let (maxx, maxy) = (maxx as usize, maxy as usize);

            let area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
            if area.abs() < 1e-4 {
                continue;
            }
            let inv_a = 1.0 / area;

            let mut fn_ = p1.sub(p0).cross(p2.sub(p0)).normalize();
            if fn_.dot(cam.eye.sub(p0)) < 0.0 {
                fn_ = fn_.scale(-1.0);
            }
            let diff1 = fn_.dot(light1.scale(-1.0)).max(0.0);
            let diff2 = fn_.dot(light2.scale(-1.0)).max(0.0);
            let shade = (0.36 + 0.58 * diff1 + 0.24 * diff2).min(1.15);
            let cr = (br * shade).min(255.0) as u8;
            let cg = (bg * shade).min(255.0) as u8;
            let cb = (bb * shade).min(255.0) as u8;

            for y in miny..=maxy {
                let py = y as f32 + 0.5;
                for x in minx..=maxx {
                    let px = x as f32 + 0.5;
                    let w0 = ((x1 - px) * (y2 - py) - (x2 - px) * (y1 - py)) * inv_a;
                    let w1 = ((x2 - px) * (y0 - py) - (x0 - px) * (y2 - py)) * inv_a;
                    let w2 = 1.0 - w0 - w1;
                    if w0 < -1e-4 || w1 < -1e-4 || w2 < -1e-4 {
                        continue;
                    }
                    let z = w0 * z0 + w1 * z1 + w2 * z2;
                    let idx = y * w + x;
                    if z < zbuf[idx] {
                        zbuf[idx] = z;
                        rgb[idx * 3] = cr;
                        rgb[idx * 3 + 1] = cg;
                        rgb[idx * 3 + 2] = cb;
                    }
                }
            }
        }

        // Draw crisp dark LDraw edge lines with small depth bias
        let mut e = 0;
        while e + 1 < m.edges.len() {
            let a = xform_pt_f32(&inst.mat, m.edges[e]);
            let b = xform_pt_f32(&inst.mat, m.edges[e + 1]);
            e += 2;
            let (Some((x0, y0, z0)), Some((x1, y1, z1))) = (project(a), project(b)) else {
                continue;
            };
            let steps = (x1 - x0).abs().max((y1 - y0).abs()).ceil() as i32;
            if steps <= 0 || steps > 2000 {
                continue;
            }
            for s in 0..=steps {
                let t = s as f32 / steps as f32;
                let x = (x0 + (x1 - x0) * t).round() as isize;
                let y = (y0 + (y1 - y0) * t).round() as isize;
                if x < 0 || x >= w as isize || y < 0 || y >= h as isize {
                    continue;
                }
                let z = z0 + (z1 - z0) * t - 1.2;
                let idx = (y as usize) * w + (x as usize);
                if z < zbuf[idx] {
                    rgb[idx * 3] = (rgb[idx * 3] as f32 * 0.35) as u8;
                    rgb[idx * 3 + 1] = (rgb[idx * 3 + 1] as f32 * 0.35) as u8;
                    rgb[idx * 3 + 2] = (rgb[idx * 3 + 2] as f32 * 0.35) as u8;
                }
            }
        }
    }

    let mut f = fs::File::create(&cam.out_ppm)
        .map_err(|e| format!("Failed to create {}: {}", cam.out_ppm, e))?;
    write!(f, "P6\n{} {}\n255\n", w, h).map_err(|e| e.to_string())?;
    f.write_all(&rgb).map_err(|e| e.to_string())?;
    Ok(())
}

/// Drop-in replacement for `tools/lego_inspector.cpp`: reads a `scene.txt` descriptor,
/// runs parallel eroded collision auditing (`COLLIDE <min_tris>`) and/or PPM rendering (`CAM ...`).
pub fn run_inspector_scene(parts_dir: &Path, scene_path: &Path, inset_ldu: f32) -> Result<(), String> {
    let text = fs::read_to_string(scene_path)
        .map_err(|e| format!("Cannot open scene {}: {}", scene_path.display(), e))?;

    let mut insts: Vec<SceneInst> = Vec::new();
    let mut cams: Vec<RenderCam> = Vec::new();
    let mut do_collide = false;
    let mut min_tris = 4usize;

    for raw in text.lines() {
        let line = raw.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let mut it = line.split_whitespace();
        let Some(cmd) = it.next() else { continue };
        match cmd {
            "COLLIDE" => {
                do_collide = true;
                if let Some(v) = it.next().and_then(|s| s.parse::<usize>().ok()) {
                    min_tris = v;
                }
            }
            "CAM" => {
                let toks: Vec<&str> = it.collect();
                if toks.len() >= 10 {
                    cams.push(RenderCam {
                        out_ppm: toks[0].to_string(),
                        w: toks[1].parse().unwrap_or(520),
                        h: toks[2].parse().unwrap_or(360),
                        eye: Vec3f::new(
                            toks[3].parse().unwrap_or(0.0),
                            toks[4].parse().unwrap_or(0.0),
                            toks[5].parse().unwrap_or(0.0),
                        ),
                        target: Vec3f::new(
                            toks[6].parse().unwrap_or(0.0),
                            toks[7].parse().unwrap_or(0.0),
                            toks[8].parse().unwrap_or(0.0),
                        ),
                        fov_deg: toks[9].parse().unwrap_or(38.0),
                    });
                }
            }
            "PART" => {
                let toks: Vec<&str> = line.split_whitespace().collect();
                if toks.len() >= 23 {
                    let part_id = toks[2].to_string();
                    let submodel = toks[3].to_string();
                    let r: u8 = toks[4].parse().unwrap_or(180);
                    let g: u8 = toks[5].parse().unwrap_or(180);
                    let b: u8 = toks[6].parse().unwrap_or(180);
                    let mut mat = [0.0f32; 16];
                    for k in 0..16 {
                        mat[k] = toks[7 + k].parse().unwrap_or(0.0);
                    }
                    let comment = if toks.len() > 23 {
                        toks[23..].join(" ")
                    } else {
                        String::new()
                    };
                    insts.push(SceneInst {
                        part_id,
                        submodel,
                        comment,
                        rgb: [r, g, b],
                        mat,
                    });
                }
            }
            _ => {}
        }
    }

    let meshes = MeshDb::load_for_parts(
        parts_dir,
        insts.iter().map(|i| i.part_id.clone()),
    );

    if do_collide {
        let eroded: Vec<Option<ErodedInst>> = insts
            .iter()
            .map(|inst| {
                meshes
                    .meshes
                    .get(&inst.part_id)
                    .map(|m| build_eroded_inst(m, &inst.mat, inset_ldu))
            })
            .collect();

        let n = insts.len();
        let n_threads = thread::available_parallelism()
            .map(|x| x.get())
            .unwrap_or(4)
            .min(n.max(1));

        let mut hits: Vec<(usize, usize, usize, Vec3f)> = thread::scope(|scope| {
            let mut handles = Vec::new();
            for tid in 0..n_threads {
                let eroded_ref = &eroded;
                handles.push(scope.spawn(move || {
                    let mut local = Vec::new();
                    let mut i = tid;
                    while i < n {
                        if let Some(ea) = &eroded_ref[i] {
                            for j in (i + 1)..n {
                                if let Some(eb) = &eroded_ref[j] {
                                    if let Some((cnt, avg)) =
                                        count_eroded_pair_hits(ea, eb, min_tris)
                                    {
                                        local.push((i, j, cnt, avg));
                                    }
                                }
                            }
                        }
                        i += n_threads;
                    }
                    local
                }));
            }
            let mut all = Vec::new();
            for h in handles {
                all.extend(h.join().unwrap());
            }
            all
        });

        hits.sort_by(|a, b| b.2.cmp(&a.2));
        for (i, j, cnt, avg) in hits {
            let a = &insts[i];
            let b = &insts[j];
            println!(
                "CLASH\t{}\t{}:{}({})\t{}:{}({})\t{:.1},{:.1},{:.1}",
                cnt, a.submodel, a.part_id, a.comment, b.submodel, b.part_id, b.comment, avg.x, avg.y, avg.z
            );
        }
    }

    for cam in &cams {
        render_scene_ppm(cam, &insts, &meshes)?;
    }
    Ok(())
}
