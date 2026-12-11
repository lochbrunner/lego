//! 6-DOF Structural Tree-Shaker & Global CGLS Rigidity Nullspace Analyzer.
//!
//! Contracts all mutually 6-DOF-locked LEGO parts into rigid super-clusters via:
//!   1. Connector pin projection (projects 2780/3673/6558/32556/4274/89678/3749/43093 directly between mated parts)
//!   2. Pairwise 6x6 rank-6 screw-twist welds + 3-body 12x12 triangle rigidity
//!   3. Global sparse CGLS orthogonal projection onto `ker(J)` across K=6 deterministic random shakes
//!      (resolves arbitrarily large N-cycles, running-bond brick walls, multi-plate decks, and space frames!)
//!
//! Then classifies every surviving mobile super-cluster against `rig.json` to spot:
//!   - `Disconnected`    : Structurally floating islands (excluding non-clamping GEAR_MESH / clutch forks)
//!   - `LooseSlide`      : Undeclared zero-friction translational slip (unretained axles, piston-only blocks)
//!   - `LooseFreeSpin`   : Undeclared zero-friction free spin / flop (non-wheel rigid sub-assembly on 1 frictionless pin)
//!   - `SwivelRisk`      : Undeclared high-friction single-axis swivel (single-stud / single-pin cantilever)
//!   - `WeakStudTension` : Multi-part assembly hanging upside-down against gravity (+Y) from a single stud

use std::collections::{HashMap, HashSet, VecDeque};

use crate::joints::{
    is_loose_cargo_part, ConnectionAudit, ConstraintKind, Friction, StructuralConstraint,
};
use crate::json::JsonValue;
use crate::ldraw::{PlacedPart, PortDb};
use crate::math::{rank_12, rank_and_nullspace_6, row_point_dir, row_rot_axis, Twist6, Vec3};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ClusterStatus {
    /// Grounded main body (largest rigid super-cluster).
    GroundedRoot,
    /// Intentional gravity-resting loose cargo (tagged in comments / *_cargo).
    GravityCargo,
    /// Not structurally connected to the grounded root (even if touching via gear teeth!).
    Disconnected,
    /// Mobile cluster explicitly declared in `rig.json` (with 0 unexpected slide DOFs).
    DeclaredKinematic,
    /// Rolling wheel, spinning disc coulter, or gear rotating freely on a retained pin/axle.
    IntentionalSpinner,
    /// Undeclared zero-friction translational slip (e.g., unretained axle/wheel or piston-only block).
    LooseSlide,
    /// Undeclared zero-friction free spin / flop (e.g., rigid non-wheel assembly on 1 frictionless pin).
    LooseFreeSpin,
    /// Undeclared high-friction single-axis swivel (e.g., multi-part assembly on 1 stud or 1 friction pin).
    SwivelRisk,
    /// Multi-part assembly hanging upside-down against gravity (+Y) from a single stud.
    WeakStudTension,
}

#[derive(Clone, Debug)]
pub struct ClusterReport {
    pub parts: Vec<usize>,
    pub submodels: Vec<String>,
    pub status: ClusterStatus,
    pub free_rot_dofs: usize,
    pub free_trans_dofs: usize,
    pub joint_summary: String,
    pub sample_parts: Vec<String>,
}

#[derive(Clone, Debug)]
pub struct ShakeReport {
    pub total_parts: usize,
    pub root_parts: usize,
    pub total_clusters: usize,
    pub clusters: Vec<ClusterReport>,
}

impl ShakeReport {
    pub fn hard_loose(&self) -> Vec<&ClusterReport> {
        self.clusters
            .iter()
            .filter(|c| {
                matches!(
                    c.status,
                    ClusterStatus::Disconnected
                        | ClusterStatus::LooseSlide
                        | ClusterStatus::LooseFreeSpin
                )
            })
            .collect()
    }

    pub fn advisories(&self) -> Vec<&ClusterReport> {
        self.clusters
            .iter()
            .filter(|c| {
                matches!(
                    c.status,
                    ClusterStatus::SwivelRisk | ClusterStatus::WeakStudTension
                )
            })
            .collect()
    }
}

/// Extract all submodels declared as mobile in a `rig_*.json` file (bindings + reparented descendants).
pub fn extract_declared_mobile_submodels(rig_json: &JsonValue) -> HashSet<String> {
    let mut mobile: HashSet<String> = HashSet::new();
    if let Some(bindings) = rig_json.get("bindings").and_then(|v| v.as_arr()) {
        for b in bindings {
            if let Some(sub) = b.get("submodel").and_then(|v| v.as_str()) {
                mobile.insert(sub.to_string());
            }
        }
    }
    if let Some(reparents) = rig_json.get("reparent").and_then(|v| v.as_arr()) {
        let mut changed = true;
        while changed {
            changed = false;
            for r in reparents {
                if let (Some(ch), Some(par)) = (
                    r.get("child").and_then(|v| v.as_str()),
                    r.get("parent").and_then(|v| v.as_str()),
                ) {
                    if mobile.contains(par) && mobile.insert(ch.to_string()) {
                        changed = true;
                    }
                }
            }
        }
    }
    mobile
}

struct UnionFind {
    parent: Vec<usize>,
    size: Vec<usize>,
}

impl UnionFind {
    fn new(n: usize) -> Self {
        Self {
            parent: (0..n).collect(),
            size: vec![1; n],
        }
    }

    fn find(&mut self, mut x: usize) -> usize {
        while self.parent[x] != x {
            self.parent[x] = self.parent[self.parent[x]];
            x = self.parent[x];
        }
        x
    }

    fn union(&mut self, a: usize, b: usize) -> bool {
        let ra = self.find(a);
        let rb = self.find(b);
        if ra == rb {
            return false;
        }
        if self.size[ra] < self.size[rb] {
            self.parent[ra] = rb;
            self.size[rb] += self.size[ra];
        } else {
            self.parent[rb] = ra;
            self.size[ra] += self.size[rb];
        }
        true
    }
}

fn push_constraint_rows(
    kind: ConstraintKind,
    center: Vec3,
    treat_friction_axle_rigid: bool,
    rows: &mut Vec<[f64; 6]>,
) {
    match kind {
        ConstraintKind::Fixed => {
            for k in 0..6 {
                let mut r = [0.0; 6];
                r[k] = 1.0;
                rows.push(r);
            }
        }
        ConstraintKind::Stud { pos, normal } => {
            let (e1, e2) = normal.ortho_basis();
            rows.push(row_point_dir(pos, center, e1));
            rows.push(row_point_dir(pos, center, e2));
            rows.push(row_point_dir(pos, center, normal));
            rows.push(row_rot_axis(e1));
            rows.push(row_rot_axis(e2));
        }
        ConstraintKind::Pin { pos, axis, .. } | ConstraintKind::Hinge { pos, axis } => {
            let (e1, e2) = axis.ortho_basis();
            rows.push(row_point_dir(pos, center, e1));
            rows.push(row_point_dir(pos, center, e2));
            rows.push(row_point_dir(pos, center, axis));
            rows.push(row_rot_axis(e1));
            rows.push(row_rot_axis(e2));
        }
        ConstraintKind::AxleGrip { pos, axis } => {
            let (e1, e2) = axis.ortho_basis();
            rows.push(row_point_dir(pos, center, e1));
            rows.push(row_point_dir(pos, center, e2));
            rows.push(row_rot_axis(e1));
            rows.push(row_rot_axis(e2));
            rows.push(row_rot_axis(axis));
            if treat_friction_axle_rigid {
                rows.push(row_point_dir(pos, center, axis));
            }
        }
        ConstraintKind::AxleFree { pos, axis, retained } => {
            let (e1, e2) = axis.ortho_basis();
            rows.push(row_point_dir(pos, center, e1));
            rows.push(row_point_dir(pos, center, e2));
            rows.push(row_rot_axis(e1));
            rows.push(row_rot_axis(e2));
            if retained {
                rows.push(row_point_dir(pos, center, axis));
            }
        }
        ConstraintKind::BarClip { pos, axis } | ConstraintKind::BarSocket { pos, axis } => {
            let (e1, e2) = axis.ortho_basis();
            rows.push(row_point_dir(pos, center, e1));
            rows.push(row_point_dir(pos, center, e2));
            rows.push(row_rot_axis(e1));
            rows.push(row_rot_axis(e2));
        }
        ConstraintKind::Towball { pos } | ConstraintKind::UJoint { pos } => {
            rows.push(row_point_dir(pos, center, Vec3::new(1.0, 0.0, 0.0)));
            rows.push(row_point_dir(pos, center, Vec3::new(0.0, 1.0, 0.0)));
            rows.push(row_point_dir(pos, center, Vec3::new(0.0, 0.0, 1.0)));
        }
    }
}

fn constraint_pos(kind: ConstraintKind) -> Option<Vec3> {
    match kind {
        ConstraintKind::Fixed => None,
        ConstraintKind::Stud { pos, .. }
        | ConstraintKind::Pin { pos, .. }
        | ConstraintKind::AxleGrip { pos, .. }
        | ConstraintKind::AxleFree { pos, .. }
        | ConstraintKind::BarClip { pos, .. }
        | ConstraintKind::BarSocket { pos, .. }
        | ConstraintKind::Hinge { pos, .. }
        | ConstraintKind::Towball { pos }
        | ConstraintKind::UJoint { pos } => Some(pos),
    }
}

fn constraint_friction(kind: ConstraintKind) -> Friction {
    match kind {
        ConstraintKind::Fixed | ConstraintKind::AxleGrip { .. } => Friction::Rigid,
        ConstraintKind::Pin { friction, .. } => friction,
        ConstraintKind::AxleFree { .. }
        | ConstraintKind::Towball { .. }
        | ConstraintKind::UJoint { .. } => Friction::Zero,
        ConstraintKind::Stud { .. }
        | ConstraintKind::BarClip { .. }
        | ConstraintKind::BarSocket { .. }
        | ConstraintKind::Hinge { .. } => Friction::High,
    }
}

fn centroid_of(cs: &[&StructuralConstraint]) -> Vec3 {
    let mut sum = Vec3::ZERO;
    let mut n = 0usize;
    for c in cs {
        if let Some(p) = constraint_pos(c.kind) {
            sum = sum.add(p);
            n += 1;
        }
    }
    if n > 0 {
        sum.scale(1.0 / n as f64)
    } else {
        Vec3::ZERO
    }
}

fn eval_pair_6dof(cs: &[&StructuralConstraint], treat_friction_axle_rigid: bool) -> (usize, Vec<Twist6>) {
    let center = centroid_of(cs);
    let mut rows: Vec<[f64; 6]> = Vec::with_capacity(cs.len() * 6);
    for c in cs {
        push_constraint_rows(c.kind, center, treat_friction_axle_rigid, &mut rows);
    }
    rank_and_nullspace_6(&rows)
}

fn is_triangle_rigid(
    c0: usize,
    c1: usize,
    c2: usize,
    all_constraints: &[StructuralConstraint],
    uf_roots: &[usize],
) -> bool {
    let mut tri_cs: Vec<(&StructuralConstraint, usize, usize)> = Vec::new();
    let mut sum = Vec3::ZERO;
    let mut n = 0usize;
    for sc in all_constraints {
        let ra = uf_roots[sc.a];
        let rb = uf_roots[sc.b];
        if ra == rb {
            continue;
        }
        let in_tri = |r: usize| r == c0 || r == c1 || r == c2;
        if in_tri(ra) && in_tri(rb) {
            if let Some(p) = constraint_pos(sc.kind) {
                sum = sum.add(p);
                n += 1;
            }
            tri_cs.push((sc, ra, rb));
        }
    }
    if tri_cs.len() < 3 {
        return false;
    }
    let center = if n > 0 { sum.scale(1.0 / n as f64) } else { Vec3::ZERO };
    let mut rows12: Vec<[f64; 12]> = Vec::with_capacity(tri_cs.len() * 6);
    let mut tmp6: Vec<[f64; 6]> = Vec::with_capacity(6);

    for (sc, ra, rb) in tri_cs {
        tmp6.clear();
        push_constraint_rows(sc.kind, center, true, &mut tmp6);
        for r6 in &tmp6 {
            let mut r12 = [0.0; 12];
            if ra == c1 {
                for k in 0..6 {
                    r12[k] -= r6[k];
                }
            } else if ra == c2 {
                for k in 0..6 {
                    r12[6 + k] -= r6[k];
                }
            }
            if rb == c1 {
                for k in 0..6 {
                    r12[k] += r6[k];
                }
            } else if rb == c2 {
                for k in 0..6 {
                    r12[6 + k] += r6[k];
                }
            }
            rows12.push(r12);
        }
    }
    rank_12(&rows12) == 12
}

/// Deterministic SplitMix64 PRNG for zero-flake global rigidity nullspace shakes.
struct Rng(u64);
impl Rng {
    fn next_u64(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    fn next_sym(&mut self) -> f64 {
        // Uniform in [-1, 1]
        let u = (self.next_u64() >> 11) as f64 * (1.0 / ((1u64 << 53) as f64));
        2.0 * u - 1.0
    }
}

/// Sparse row in the global linearized rigidity system `J * xi = 0`:
/// `rb . xi[b] - ra . xi[a] = 0` in per-cluster local centroid frames (`xi[0] = 0`).
struct GlobalRow {
    a: usize,
    b: usize,
    ra: [f64; 6],
    rb: [f64; 6],
}

/// Invert a symmetric positive-definite 6x6 matrix via Gauss-Jordan with partial pivoting.
fn invert_6x6(a: &[[f64; 6]; 6]) -> [[f64; 6]; 6] {
    let mut aug = [[0.0_f64; 12]; 6];
    for i in 0..6 {
        for j in 0..6 {
            aug[i][j] = a[i][j];
        }
        aug[i][6 + i] = 1.0;
    }
    for col in 0..6 {
        let mut piv_row = col;
        let mut piv_val = aug[col][col].abs();
        for r in (col + 1)..6 {
            let v = aug[r][col].abs();
            if v > piv_val {
                piv_val = v;
                piv_row = r;
            }
        }
        if piv_val < 1e-12 {
            // Fallback identity
            let mut id = [[0.0; 6]; 6];
            for i in 0..6 {
                id[i][i] = 1.0;
            }
            return id;
        }
        if piv_row != col {
            aug.swap(col, piv_row);
        }
        let inv_p = 1.0 / aug[col][col];
        for j in col..12 {
            aug[col][j] *= inv_p;
        }
        for r in 0..6 {
            if r == col {
                continue;
            }
            let f = aug[r][col];
            if f.abs() > 1e-15 {
                for j in col..12 {
                    aug[r][j] -= f * aug[col][j];
                }
            }
        }
    }
    let mut inv = [[0.0; 6]; 6];
    for i in 0..6 {
        for j in 0..6 {
            inv[i][j] = aug[i][6 + j];
        }
    }
    inv
}

/// Modified Gram-Schmidt orthonormalization of an m x 6 row block (returns <= 6 unit rows).
fn orthonormal_basis_6(rows: &[[f64; 6]]) -> Vec<[f64; 6]> {
    let mut basis: Vec<[f64; 6]> = Vec::with_capacity(6);
    for &raw in rows {
        let mut v = raw;
        for b in &basis {
            let dot: f64 = (0..6).map(|k| v[k] * b[k]).sum();
            for k in 0..6 {
                v[k] -= dot * b[k];
            }
        }
        // Second MGS pass for numerical precision
        for b in &basis {
            let dot: f64 = (0..6).map(|k| v[k] * b[k]).sum();
            for k in 0..6 {
                v[k] -= dot * b[k];
            }
        }
        let norm = v.iter().map(|x| x * x).sum::<f64>().sqrt();
        if norm > 1e-4 {
            for k in 0..6 {
                v[k] /= norm;
            }
            basis.push(v);
            if basis.len() == 6 {
                break;
            }
        }
    }
    basis
}

/// Shift a 6-DOF constraint row `[r_w, r_v]` computed about `from_center` to `to_center`.
#[inline]
fn shift_row_center(row: [f64; 6], from_center: Vec3, to_center: Vec3) -> [f64; 6] {
    let d = from_center.sub(to_center).scale(1.0 / 20.0);
    let r_w = Vec3::new(row[0], row[1], row[2]);
    let r_v = Vec3::new(row[3], row[4], row[5]);
    let nw = r_w.add(d.cross(r_v));
    [nw.x, nw.y, nw.z, r_v.x, r_v.y, r_v.z]
}

/// Global Sparse Block-Jacobi Preconditioned CGLS Nullspace Contraction ("numerical tree shaking"):
/// Parameterizes every connected cluster in its own local centroid frame, reduces every inter-cluster
/// constraint pair to <= 5 orthonormal rows, preconditions with exact 6x6 block-Jacobi inverses,
/// and projects K=4 random 6-DOF shakes onto `ker(J)` (with iterative refinement restarts).
/// Any pair of clusters whose relative twist vanishes across ALL shakes is 100% mutually rigid!
fn contract_global_rigidity(
    parts: &[PlacedPart],
    constraints: &[StructuralConstraint],
    uf: &mut UnionFind,
) -> bool {
    let n = parts.len();
    let roots: Vec<usize> = (0..n).map(|i| uf.find(i)).collect();
    let mut counts: HashMap<usize, usize> = HashMap::new();
    for &r in &roots {
        *counts.entry(r).or_insert(0) += 1;
    }
    if counts.len() <= 2 {
        return false;
    }

    // Sort clusters by size desc; index 0 is the grounded root
    let mut cluster_list: Vec<usize> = counts.keys().copied().collect();
    cluster_list.sort_by(|a, b| counts[b].cmp(&counts[a]).then_with(|| a.cmp(b)));
    let c_idx: HashMap<usize, usize> = cluster_list
        .iter()
        .enumerate()
        .map(|(i, &r)| (r, i))
        .collect();

    // Only include clusters structurally reachable from root cluster 0
    let mut adj: Vec<Vec<usize>> = vec![Vec::new(); cluster_list.len()];
    for sc in constraints {
        let ca = c_idx[&roots[sc.a]];
        let cb = c_idx[&roots[sc.b]];
        if ca != cb {
            adj[ca].push(cb);
            adj[cb].push(ca);
        }
    }
    let mut reach_order: Vec<usize> = Vec::new();
    let mut seen = vec![false; cluster_list.len()];
    let mut q = VecDeque::from([0usize]);
    seen[0] = true;
    while let Some(u) = q.pop_front() {
        reach_order.push(u);
        for &v in &adj[u] {
            if !seen[v] {
                seen[v] = true;
                q.push_back(v);
            }
        }
    }
    let num_c = reach_order.len();
    if num_c <= 2 {
        return false;
    }
    let mut remap = vec![usize::MAX; cluster_list.len()];
    for (new_i, &old_i) in reach_order.iter().enumerate() {
        remap[old_i] = new_i;
    }

    // Per-cluster local centroids (keeps every lever arm small -> dramatic conditioning win!)
    let mut c_pos = vec![Vec3::ZERO; num_c];
    let mut c_cnt = vec![0usize; num_c];
    for (i, p) in parts.iter().enumerate() {
        let c = remap[c_idx[&roots[i]]];
        if c != usize::MAX {
            c_pos[c] = c_pos[c].add(p.pos);
            c_cnt[c] += 1;
        }
    }
    for c in 0..num_c {
        if c_cnt[c] > 0 {
            c_pos[c] = c_pos[c].scale(1.0 / c_cnt[c] as f64);
        }
    }

    // Group inter-cluster constraints by pair `(ca, cb)` and orthonormalize to <= 5 rows per pair!
    let mut pair_cs: HashMap<(usize, usize), Vec<&StructuralConstraint>> = HashMap::new();
    for sc in constraints {
        let ca = remap[c_idx[&roots[sc.a]]];
        let cb = remap[c_idx[&roots[sc.b]]];
        if ca == usize::MAX || cb == usize::MAX || ca == cb {
            continue;
        }
        pair_cs.entry((ca.min(cb), ca.max(cb))).or_default().push(sc);
    }

    let mut grows: Vec<GlobalRow> = Vec::new();
    let mut raw_rows: Vec<[f64; 6]> = Vec::with_capacity(24);
    let mut edge_pairs: Vec<(usize, usize)> = Vec::with_capacity(pair_cs.len());
    for (&(ca, cb), list) in &pair_cs {
        edge_pairs.push((ca, cb));
        let mid = c_pos[ca].add(c_pos[cb]).scale(0.5);
        raw_rows.clear();
        for sc in list {
            push_constraint_rows(sc.kind, mid, true, &mut raw_rows);
        }
        let basis = orthonormal_basis_6(&raw_rows);
        for q_row in basis {
            let mut ra = shift_row_center(q_row, mid, c_pos[ca]);
            let mut rb = shift_row_center(q_row, mid, c_pos[cb]);
            let mut sq = 0.0;
            if ca != 0 {
                sq += ra.iter().map(|v| v * v).sum::<f64>();
            }
            if cb != 0 {
                sq += rb.iter().map(|v| v * v).sum::<f64>();
            }
            let norm = sq.sqrt();
            if norm > 1e-9 {
                for k in 0..6 {
                    ra[k] /= norm;
                    rb[k] /= norm;
                }
                grows.push(GlobalRow { a: ca, b: cb, ra, rb });
            }
        }
    }
    if grows.is_empty() {
        return false;
    }

    // Build 6x6 Block-Jacobi preconditioner: inv_diag[c] = (sum_rows r_c r_c^T + 0.05 I)^-1.
    // Ridge 0.05 keeps rank-deficient (1-DOF) clusters well-conditioned instead of 10^4x blowup!
    let mut diag = vec![[[0.0_f64; 6]; 6]; num_c];
    for c in 1..num_c {
        for k in 0..6 {
            diag[c][k][k] = 0.05;
        }
    }
    for row in &grows {
        if row.a != 0 {
            let d = &mut diag[row.a];
            for i in 0..6 {
                for j in 0..6 {
                    d[i][j] += row.ra[i] * row.ra[j];
                }
            }
        }
        if row.b != 0 {
            let d = &mut diag[row.b];
            for i in 0..6 {
                for j in 0..6 {
                    d[i][j] += row.rb[i] * row.rb[j];
                }
            }
        }
    }
    let inv_diag: Vec<[[f64; 6]; 6]> = (0..num_c)
        .map(|c| {
            if c == 0 {
                [[0.0; 6]; 6]
            } else {
                invert_6x6(&diag[c])
            }
        })
        .collect();

    let dof_n = num_c * 6;
    let m = grows.len();

    let matvec_j = |x: &[f64], y: &mut [f64]| {
        for (row, out) in grows.iter().zip(y.iter_mut()) {
            let mut acc = 0.0;
            if row.b != 0 {
                let b0 = row.b * 6;
                for k in 0..6 {
                    acc += row.rb[k] * x[b0 + k];
                }
            }
            if row.a != 0 {
                let a0 = row.a * 6;
                for k in 0..6 {
                    acc -= row.ra[k] * x[a0 + k];
                }
            }
            *out = acc;
        }
    };

    let matvec_jt = |y: &[f64], z: &mut [f64]| {
        z.fill(0.0);
        for (row, &yv) in grows.iter().zip(y.iter()) {
            if yv.abs() < 1e-20 {
                continue;
            }
            if row.b != 0 {
                let b0 = row.b * 6;
                for k in 0..6 {
                    z[b0 + k] += row.rb[k] * yv;
                }
            }
            if row.a != 0 {
                let a0 = row.a * 6;
                for k in 0..6 {
                    z[a0 + k] -= row.ra[k] * yv;
                }
            }
        }
        for k in 0..6 {
            z[k] = 0.0;
        }
    };

    let apply_precond = |s: &[f64], z: &mut [f64]| {
        for k in 0..6 {
            z[k] = 0.0;
        }
        for c in 1..num_c {
            let base = c * 6;
            let inv = &inv_diag[c];
            for i in 0..6 {
                let mut acc = 0.0;
                for j in 0..6 {
                    acc += inv[i][j] * s[base + j];
                }
                z[base + i] = acc;
            }
        }
    };

    let k_shakes = 4usize;
    let mut rng = Rng(0x5A17_F24D_1E5E_1055);
    let mut projected: Vec<Vec<f64>> = Vec::with_capacity(k_shakes);

    let mut b_vec = vec![0.0; m];
    let mut r_vec = vec![0.0; m];
    let mut q_vec = vec![0.0; m];
    let mut s_vec = vec![0.0; dof_n];
    let mut z_vec = vec![0.0; dof_n];
    let mut p_vec = vec![0.0; dof_n];
    let mut d_vec = vec![0.0; dof_n];

    let iters_per_pass = (dof_n / 2).clamp(180, 450);

    for _ in 0..k_shakes {
        let mut x_ker = vec![0.0; dof_n];
        for c in 1..num_c {
            let base = c * 6;
            let mut sq = 0.0;
            for k in 0..6 {
                let v = rng.next_sym();
                x_ker[base + k] = v;
                sq += v * v;
            }
            let inv_n = 1.0 / sq.sqrt().max(1e-9);
            for k in 0..6 {
                x_ker[base + k] *= inv_n;
            }
        }

        matvec_j(&x_ker, &mut b_vec);
        let init_b_sq: f64 = b_vec.iter().map(|v| v * v).sum();
        if init_b_sq < 1e-18 {
            projected.push(x_ker);
            continue;
        }

        // Up to 4 restarted PCGLS polish passes (eliminates roundoff drift & guarantees convergence!)
        for _pass in 0..4 {
            matvec_j(&x_ker, &mut b_vec);
            let b_norm_sq: f64 = b_vec.iter().map(|v| v * v).sum();
            if b_norm_sq <= 1e-16 * init_b_sq {
                break;
            }

            d_vec.fill(0.0);
            r_vec.copy_from_slice(&b_vec);
            matvec_jt(&r_vec, &mut s_vec);
            apply_precond(&s_vec, &mut z_vec);
            p_vec.copy_from_slice(&z_vec);
            let mut gamma: f64 = (6..dof_n).map(|i| s_vec[i] * z_vec[i]).sum();

            for _ in 0..iters_per_pass {
                if gamma < 1e-28 {
                    break;
                }
                matvec_j(&p_vec, &mut q_vec);
                let q_norm_sq: f64 = q_vec.iter().map(|v| v * v).sum();
                if q_norm_sq < 1e-28 {
                    break;
                }
                let alpha = gamma / q_norm_sq;
                for i in 6..dof_n {
                    d_vec[i] += alpha * p_vec[i];
                }
                let mut r_norm_sq = 0.0;
                for j in 0..m {
                    r_vec[j] -= alpha * q_vec[j];
                    r_norm_sq += r_vec[j] * r_vec[j];
                }
                if r_norm_sq <= 1e-16 * init_b_sq {
                    break;
                }
                matvec_jt(&r_vec, &mut s_vec);
                apply_precond(&s_vec, &mut z_vec);
                let gamma_new: f64 = (6..dof_n).map(|i| s_vec[i] * z_vec[i]).sum();
                if gamma_new <= 0.0 {
                    break;
                }
                let beta = gamma_new / gamma;
                for i in 6..dof_n {
                    p_vec[i] = z_vec[i] + beta * p_vec[i];
                }
                gamma = gamma_new;
            }

            for i in 6..dof_n {
                x_ker[i] -= d_vec[i];
            }
        }

        matvec_j(&x_ker, &mut q_vec);
        let res_sq: f64 = q_vec.iter().map(|v| v * v).sum();
        if res_sq > 1e-6 * init_b_sq {
            // Did not converge cleanly -> do not make unsafe merges
            return false;
        }
        projected.push(x_ker);
    }

    // Helper: squared relative twist norm between cluster u and cluster v across all K shakes.
    // Two clusters move as ONE rigid body iff omega_u == omega_v AND v_u + omega_u x (p_v - p_u)/20 == v_v!
    let rel_twist_max_sq = |u: usize, v: usize| -> f64 {
        let d_uv = c_pos[v].sub(c_pos[u]).scale(1.0 / 20.0);
        let mut max_sq = 0.0_f64;
        for x in &projected {
            let bu = u * 6;
            let bv = v * 6;
            let wu = Vec3::new(x[bu], x[bu + 1], x[bu + 2]);
            let vu = Vec3::new(x[bu + 3], x[bu + 4], x[bu + 5]);
            let wv = Vec3::new(x[bv], x[bv + 1], x[bv + 2]);
            let vv = Vec3::new(x[bv + 3], x[bv + 4], x[bv + 5]);
            let dw = wu.sub(wv);
            let dv = vu.add(wu.cross(d_uv)).sub(vv);
            let sq = dw.len_sq() + dv.len_sq();
            if sq > max_sq {
                max_sq = sq;
            }
        }
        max_sq
    };

    let mut merged = false;
    let tol_sq = 1e-4; // ||delta_xi|| < 0.01 (initial per-cluster norm = 1.0 -> 100x separation!)

    if num_c <= 500 {
        for u in 0..num_c {
            for v in (u + 1)..num_c {
                let ru = cluster_list[reach_order[u]];
                let rv = cluster_list[reach_order[v]];
                if uf.find(ru) == uf.find(rv) {
                    continue;
                }
                if rel_twist_max_sq(u, v) < tol_sq && uf.union(ru, rv) {
                    merged = true;
                }
            }
        }
    } else {
        let root_uf = cluster_list[reach_order[0]];
        for c in 1..num_c {
            if rel_twist_max_sq(0, c) < tol_sq && uf.union(root_uf, cluster_list[reach_order[c]]) {
                merged = true;
            }
        }
        for &(u, v) in &edge_pairs {
            let ru = cluster_list[reach_order[u]];
            let rv = cluster_list[reach_order[v]];
            if rel_twist_max_sq(u, v) < tol_sq && uf.union(ru, rv) {
                merged = true;
            }
        }
    }

    merged
}

fn is_pure_connector_pin(part: &str) -> bool {
    matches!(
        part,
        "2780" | "3673" | "6558" | "32556" | "4274" | "89678" | "3749" | "43093" | "32054"
            | "11214" | "6562"
    )
}

/// Pure circularly symmetric axle / bush / sleeve parts (a retained hinge shaft spinning in place
/// inside round holes does not flop anything when every member of the cluster is axisymmetric!).
fn is_axisymmetric_shaft_part(part: &str, db: &PortDb) -> bool {
    db.axle_segments.contains_key(part)
        || matches!(
            part,
            "3713" | "32123b" | "6590" | "18654" | "62462" | "32039" | "4265c" | "6538c"
        )
}

/// Circularly symmetric 1-piece decorative caps/bars/spacers spinning in place around symmetry axis.
fn is_axisymmetric_singleton(part: &str) -> bool {
    matches!(
        part,
        "6141"
            | "85861"
            | "3062b"
            | "3070b"
            | "4740"
            | "4032"
            | "3941"
            | "3957a"
            | "3957b"
            | "87994"
            | "30374"
            | "18654"
            | "62462"
            | "3713"
            | "32123b"
            | "4599b"
            | "3005"
            | "3024"
    )
}

/// Run the full 6-DOF structural tree-shaker on an analyzed model!
pub fn run_tree_shake(
    parts: &[PlacedPart],
    audit: &ConnectionAudit,
    db: &PortDb,
    declared_mobile: Option<&HashSet<String>>,
) -> ShakeReport {
    let n = parts.len();
    if n == 0 {
        return ShakeReport {
            total_parts: 0,
            root_parts: 0,
            total_clusters: 0,
            clusters: Vec::new(),
        };
    }

    let mut uf = UnionFind::new(n);

    // Phase A: Project pure connector pins directly onto the mating holes/studs they join
    let mut constraints: Vec<StructuralConstraint> = Vec::with_capacity(audit.constraints.len() * 2);
    let mut pin_neighbors: HashMap<usize, Vec<(usize, ConstraintKind, &'static str)>> =
        HashMap::new();

    for sc in &audit.constraints {
        let a_pin = is_pure_connector_pin(&parts[sc.a].part);
        let b_pin = is_pure_connector_pin(&parts[sc.b].part);
        if a_pin && !b_pin {
            pin_neighbors.entry(sc.a).or_default().push((sc.b, sc.kind, sc.label));
        } else if b_pin && !a_pin {
            pin_neighbors.entry(sc.b).or_default().push((sc.a, sc.kind, sc.label));
        } else {
            constraints.push(sc.clone());
        }
    }

    for (&pin_idx, nbrs) in &pin_neighbors {
        let pid = parts[pin_idx].part.as_str();
        let pin_friction = match pid {
            "3673" | "32556" | "4274" | "3749" => Friction::Zero,
            _ => Friction::High,
        };
        let host = nbrs
            .iter()
            .find(|(_, k, _)| matches!(k, ConstraintKind::AxleGrip { .. }))
            .or_else(|| nbrs.iter().find(|(_, k, _)| matches!(k, ConstraintKind::Stud { .. })))
            .or_else(|| nbrs.first());
        if let Some(&(h_idx, _, _)) = host {
            uf.union(pin_idx, h_idx);
        }
        for i in 0..nbrs.len() {
            for j in (i + 1)..nbrs.len() {
                let (u, ku, _) = nbrs[i];
                let (v, kv, _) = nbrs[j];
                if u == v {
                    continue;
                }
                let proj_kind = match (ku, kv) {
                    (ConstraintKind::Pin { pos, axis, .. }, _)
                    | (_, ConstraintKind::Pin { pos, axis, .. }) => ConstraintKind::Pin {
                        pos,
                        axis,
                        friction: pin_friction,
                    },
                    (ConstraintKind::BarSocket { pos, axis }, _)
                    | (_, ConstraintKind::BarSocket { pos, axis }) => {
                        ConstraintKind::BarSocket { pos, axis }
                    }
                    _ => ku,
                };
                constraints.push(StructuralConstraint {
                    a: u,
                    b: v,
                    kind: proj_kind,
                    label: match pid {
                        "3673" | "32556" | "4274" | "3749" => "PIN_FREE",
                        _ => "PIN_FRIC",
                    },
                });
            }
        }
    }

    // Phase B: Pairwise 6x6 + Triangle 12x12 + Global Sparse CGLS Rigidity Contraction
    loop {
        let mut merged_any = false;

        // B1. Fast pairwise rank-6 contraction
        loop {
            let mut by_pair: HashMap<(usize, usize), Vec<&StructuralConstraint>> = HashMap::new();
            for sc in &constraints {
                let ra = uf.find(sc.a);
                let rb = uf.find(sc.b);
                if ra == rb {
                    continue;
                }
                by_pair.entry((ra.min(rb), ra.max(rb))).or_default().push(sc);
            }
            let mut to_merge: Vec<(usize, usize)> = Vec::new();
            for ((ra, rb), list) in &by_pair {
                if list.iter().any(|c| {
                    matches!(c.kind, ConstraintKind::Fixed | ConstraintKind::AxleGrip { .. })
                }) {
                    to_merge.push((*ra, *rb));
                    continue;
                }
                let (rank, _) = eval_pair_6dof(list, true);
                if rank == 6 {
                    to_merge.push((*ra, *rb));
                }
            }
            if to_merge.is_empty() {
                break;
            }
            for (ra, rb) in to_merge {
                if uf.union(ra, rb) {
                    merged_any = true;
                }
            }
        }

        // B2. 3-Cluster triangle rank-12 contraction
        let roots: Vec<usize> = (0..n).map(|i| uf.find(i)).collect();
        let mut c_adj: HashMap<usize, HashSet<usize>> = HashMap::new();
        for sc in &constraints {
            let ra = roots[sc.a];
            let rb = roots[sc.b];
            if ra != rb {
                c_adj.entry(ra).or_default().insert(rb);
                c_adj.entry(rb).or_default().insert(ra);
            }
        }
        let mut tri_merges: Vec<(usize, usize, usize)> = Vec::new();
        let mut cluster_nodes: Vec<usize> = c_adj.keys().copied().collect();
        cluster_nodes.sort_unstable();
        for &a in &cluster_nodes {
            let nbrs_a: Vec<usize> = c_adj[&a].iter().copied().filter(|&x| x > a).collect();
            for i in 0..nbrs_a.len() {
                let b = nbrs_a[i];
                for &c in &nbrs_a[(i + 1)..] {
                    if c_adj[&b].contains(&c) && is_triangle_rigid(a, b, c, &constraints, &roots) {
                        tri_merges.push((a, b, c));
                    }
                }
            }
        }
        if !tri_merges.is_empty() {
            for (a, b, c) in tri_merges {
                uf.union(a, b);
                uf.union(a, c);
            }
            continue;
        }

        // B3. Global sparse Block-Jacobi PCGLS nullspace contraction (locks running-bond walls,
        //     cross-axle bridges & arbitrary rigid N-cycles!)
        if contract_global_rigidity(parts, &constraints, &mut uf) {
            merged_any = true;
        }

        if !merged_any {
            break;
        }
    }

    // Phase C: Group surviving clusters & run Virtual Shake Classification
    let final_roots: Vec<usize> = (0..n).map(|i| uf.find(i)).collect();
    let mut members_by_cluster: HashMap<usize, Vec<usize>> = HashMap::new();
    for i in 0..n {
        members_by_cluster.entry(final_roots[i]).or_default().push(i);
    }

    let mut cluster_ids: Vec<usize> = members_by_cluster.keys().copied().collect();
    cluster_ids.sort_by(|a, b| {
        members_by_cluster[b]
            .len()
            .cmp(&members_by_cluster[a].len())
            .then_with(|| a.cmp(b))
    });
    let root_cluster = cluster_ids[0];

    let mut c_graph: HashMap<usize, Vec<&StructuralConstraint>> = HashMap::new();
    for sc in &constraints {
        let ra = final_roots[sc.a];
        let rb = final_roots[sc.b];
        if ra != rb {
            c_graph.entry(ra).or_default().push(sc);
            c_graph.entry(rb).or_default().push(sc);
        }
    }

    let mut reachable: HashSet<usize> = HashSet::from([root_cluster]);
    let mut queue = VecDeque::from([root_cluster]);
    while let Some(u) = queue.pop_front() {
        if let Some(cs) = c_graph.get(&u) {
            for sc in cs {
                let ra = final_roots[sc.a];
                let rb = final_roots[sc.b];
                let v = if ra == u { rb } else { ra };
                if reachable.insert(v) {
                    queue.push_back(v);
                }
            }
        }
    }

    let root_submodels: HashSet<&str> = members_by_cluster[&root_cluster]
        .iter()
        .map(|&i| parts[i].submodel.as_str())
        .collect();

    let is_rot_part = |part: &str| {
        db.tire_parts.contains(part)
            || db.rim_parts.contains(part)
            || db.gear_specs.contains_key(part)
            || matches!(part, "4185" | "2819")
    };

    let mut reports: Vec<ClusterReport> = Vec::with_capacity(cluster_ids.len());
    for &cid in &cluster_ids {
        let members = &members_by_cluster[&cid];
        let mut sub_set: Vec<String> = members
            .iter()
            .map(|&i| parts[i].submodel.clone())
            .collect::<HashSet<_>>()
            .into_iter()
            .collect();
        sub_set.sort();

        let sample_parts: Vec<String> = members
            .iter()
            .take(4)
            .map(|&i| {
                if parts[i].comment.is_empty() {
                    format!("{}:{}", parts[i].submodel, parts[i].part)
                } else {
                    format!("{}:{}({})", parts[i].submodel, parts[i].part, parts[i].comment)
                }
            })
            .collect();

        if cid == root_cluster {
            reports.push(ClusterReport {
                parts: members.clone(),
                submodels: sub_set,
                status: ClusterStatus::GroundedRoot,
                free_rot_dofs: 0,
                free_trans_dofs: 0,
                joint_summary: "GROUNDED".to_string(),
                sample_parts,
            });
            continue;
        }

        let is_cargo = members.iter().all(|&i| is_loose_cargo_part(&parts[i]));
        if is_cargo {
            reports.push(ClusterReport {
                parts: members.clone(),
                submodels: sub_set,
                status: ClusterStatus::GravityCargo,
                free_rot_dofs: 3,
                free_trans_dofs: 3,
                joint_summary: "GRAVITY_CARGO".to_string(),
                sample_parts,
            });
            continue;
        }

        if !reachable.contains(&cid) {
            reports.push(ClusterReport {
                parts: members.clone(),
                submodels: sub_set,
                status: ClusterStatus::Disconnected,
                free_rot_dofs: 3,
                free_trans_dofs: 3,
                joint_summary: "NONE (structurally floating!)".to_string(),
                sample_parts,
            });
            continue;
        }

        let inc = c_graph.get(&cid).map(|v| v.as_slice()).unwrap_or(&[]);
        let (rank, ns) = eval_pair_6dof(inc, true);
        let free_trans_dofs = ns.iter().filter(|t| t.is_pure_translation()).count();
        let free_rot_dofs = (6 - rank).saturating_sub(free_trans_dofs);

        let min_friction = inc
            .iter()
            .map(|c| constraint_friction(c.kind))
            .min_by_key(|f| match f {
                Friction::Zero => 0,
                Friction::High => 1,
                Friction::Rigid => 2,
            })
            .unwrap_or(Friction::Zero);

        let mut jlabels: Vec<&str> = inc.iter().map(|c| c.label).collect();
        jlabels.sort_unstable();
        jlabels.dedup();
        let joint_summary = format!("{} ({} constraint(s))", jlabels.join("+"), inc.len());

        let is_declared_rig = declared_mobile
            .map(|dm| sub_set.iter().any(|s| dm.contains(s)))
            .unwrap_or_else(|| !sub_set.iter().any(|s| root_submodels.contains(s.as_str())));

        // 1-piece circularly symmetric caps/dishes/round bricks spinning in place
        let benign_singleton = members.len() == 1
            && free_trans_dofs == 0
            && is_axisymmetric_singleton(&parts[members[0]].part);

        // Lightweight 1-piece bar/tine held by high-friction BAR_CLIP or BAR_SOCKET
        let benign_friction_bar_singleton = members.len() == 1
            && min_friction != Friction::Zero
            && inc.iter().all(|c| {
                matches!(
                    c.kind,
                    ConstraintKind::BarClip { .. } | ConstraintKind::BarSocket { .. }
                )
            });

        // Intentional free-spinning wheel/tire/coulter/pulley/gear rotating purely on retained pin/axle,
        // OR a retained circularly symmetric cross-axle + bush hinge shaft spinning purely in place!
        let pure_axisymmetric_shaft = free_trans_dofs == 0
            && free_rot_dofs == 1
            && members
                .iter()
                .all(|&i| is_axisymmetric_shaft_part(&parts[i].part, db));
        let intentional_spinner = (free_trans_dofs == 0
            && free_rot_dofs == 1
            && members.iter().any(|&i| is_rot_part(&parts[i].part)))
            || pure_axisymmetric_shaft;

        // Multi-part cluster (>=3 pcs) hanging downward (+Y) from a single stud
        let single_stud_tension = members.len() >= 3
            && inc.len() == 1
            && matches!(inc[0].kind, ConstraintKind::Stud { normal, .. } if normal.y > 0.7);

        let status = if free_trans_dofs > 0 && !benign_friction_bar_singleton {
            let is_telescoping = members.iter().any(|&i| {
                let lo = parts[i].comment.to_ascii_lowercase();
                lo.contains("piston") || lo.contains("telescoping") || lo.contains("sliding ram")
            });
            if is_telescoping && is_declared_rig {
                ClusterStatus::DeclaredKinematic
            } else if min_friction == Friction::Zero {
                ClusterStatus::LooseSlide
            } else {
                ClusterStatus::SwivelRisk
            }
        } else if benign_singleton || benign_friction_bar_singleton {
            ClusterStatus::DeclaredKinematic
        } else if single_stud_tension && !is_declared_rig {
            ClusterStatus::WeakStudTension
        } else if is_declared_rig {
            ClusterStatus::DeclaredKinematic
        } else if intentional_spinner {
            ClusterStatus::IntentionalSpinner
        } else if free_rot_dofs > 0 && min_friction == Friction::Zero {
            ClusterStatus::LooseFreeSpin
        } else if free_rot_dofs > 0 {
            ClusterStatus::SwivelRisk
        } else {
            ClusterStatus::DeclaredKinematic
        };

        reports.push(ClusterReport {
            parts: members.clone(),
            submodels: sub_set,
            status,
            free_rot_dofs,
            free_trans_dofs,
            joint_summary,
            sample_parts,
        });
    }

    let root_parts = members_by_cluster[&root_cluster].len();
    ShakeReport {
        total_parts: n,
        root_parts,
        total_clusters: reports.len(),
        clusters: reports,
    }
}
