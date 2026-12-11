//! 3D vector/matrix math, coaxial segment utilities, and 6-DOF / 12-DOF screw-twist rigidity solver.

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Vec3 {
    pub x: f64,
    pub y: f64,
    pub z: f64,
}

impl Vec3 {
    pub const ZERO: Vec3 = Vec3 { x: 0.0, y: 0.0, z: 0.0 };

    #[inline]
    pub const fn new(x: f64, y: f64, z: f64) -> Self {
        Self { x, y, z }
    }

    #[inline]
    pub fn add(self, o: Vec3) -> Vec3 {
        Vec3::new(self.x + o.x, self.y + o.y, self.z + o.z)
    }

    #[inline]
    pub fn sub(self, o: Vec3) -> Vec3 {
        Vec3::new(self.x - o.x, self.y - o.y, self.z - o.z)
    }

    #[inline]
    pub fn scale(self, s: f64) -> Vec3 {
        Vec3::new(self.x * s, self.y * s, self.z * s)
    }

    #[inline]
    pub fn dot(self, o: Vec3) -> f64 {
        self.x * o.x + self.y * o.y + self.z * o.z
    }

    #[inline]
    pub fn cross(self, o: Vec3) -> Vec3 {
        Vec3::new(
            self.y * o.z - self.z * o.y,
            self.z * o.x - self.x * o.z,
            self.x * o.y - self.y * o.x,
        )
    }

    #[inline]
    pub fn len_sq(self) -> f64 {
        self.dot(self)
    }

    #[inline]
    pub fn len(self) -> f64 {
        self.len_sq().sqrt()
    }

    #[inline]
    pub fn dist(self, o: Vec3) -> f64 {
        self.sub(o).len()
    }

    #[inline]
    pub fn norm(self) -> Vec3 {
        let l = self.len();
        if l > 1e-9 {
            self.scale(1.0 / l)
        } else {
            Vec3::ZERO
        }
    }

    /// Return two unit vectors orthogonal to `self` (assuming `self` is unit length).
    pub fn ortho_basis(self) -> (Vec3, Vec3) {
        let u = self.norm();
        let ref_v = if u.x.abs() < 0.8 {
            Vec3::new(1.0, 0.0, 0.0)
        } else {
            Vec3::new(0.0, 1.0, 0.0)
        };
        let e1 = u.cross(ref_v).norm();
        let e2 = u.cross(e1).norm();
        (e1, e2)
    }
}

/// Row-major 3x3 matrix `m[row][col]`.
#[derive(Clone, Copy, Debug)]
pub struct Mat3(pub [[f64; 3]; 3]);

impl Mat3 {
    pub const IDENTITY: Mat3 = Mat3([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]);

    #[inline]
    pub fn mul_vec(self, v: Vec3) -> Vec3 {
        let m = self.0;
        Vec3::new(
            m[0][0] * v.x + m[0][1] * v.y + m[0][2] * v.z,
            m[1][0] * v.x + m[1][1] * v.y + m[1][2] * v.z,
            m[2][0] * v.x + m[2][1] * v.y + m[2][2] * v.z,
        )
    }

    #[inline]
    pub fn mul(self, o: Mat3) -> Mat3 {
        let mut r = [[0.0; 3]; 3];
        for i in 0..3 {
            for j in 0..3 {
                r[i][j] = self.0[i][0] * o.0[0][j]
                    + self.0[i][1] * o.0[1][j]
                    + self.0[i][2] * o.0[2][j];
            }
        }
        Mat3(r)
    }

    #[inline]
    pub fn transpose(self) -> Mat3 {
        let m = self.0;
        Mat3([
            [m[0][0], m[1][0], m[2][0]],
            [m[0][1], m[1][1], m[2][1]],
            [m[0][2], m[1][2], m[2][2]],
        ])
    }

    #[inline]
    pub fn det(self) -> f64 {
        let m = self.0;
        m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
    }

    pub fn is_90deg(self, tol: f64) -> bool {
        for r in &self.0 {
            for &v in r {
                if v.abs() > tol && (v.abs() - 1.0).abs() > tol {
                    return false;
                }
            }
        }
        true
    }

    pub fn diff_l1(self, o: Mat3) -> f64 {
        let mut s = 0.0;
        for r in 0..3 {
            for c in 0..3 {
                s += (self.0[r][c] - o.0[r][c]).abs();
            }
        }
        s
    }
}

#[inline]
pub fn to_world(pos: Vec3, rot: Mat3, local_pt: Vec3) -> Vec3 {
    pos.add(rot.mul_vec(local_pt))
}

#[inline]
pub fn to_local(pos: Vec3, rot: Mat3, world_pt: Vec3) -> Vec3 {
    rot.transpose().mul_vec(world_pt.sub(pos))
}

/// Return `(radial_dist, t_along_segment_ldu, seg_len)`.
pub fn point_to_segment_radial_and_t(pt: Vec3, p0: Vec3, p1: Vec3) -> (f64, f64, f64) {
    let d = p1.sub(p0);
    let l = d.len();
    if l < 1e-9 {
        return (pt.dist(p0), 0.0, 0.0);
    }
    let u = d.scale(1.0 / l);
    let rel = pt.sub(p0);
    let t = rel.dot(u);
    let proj = p0.add(u.scale(t));
    (pt.dist(proj), t, l)
}

/// Check if two 3D line segments are coaxial and overlap axially.
/// Returns `(is_match, radial_err, overlap_len)`.
pub fn segments_coaxial_overlap(
    a0: Vec3,
    a1: Vec3,
    b0: Vec3,
    b1: Vec3,
    max_radial: f64,
    min_cos: f64,
) -> (bool, f64, f64) {
    let da = a1.sub(a0);
    let db = b1.sub(b0);
    let la = da.len();
    let lb = db.len();
    if la < 1e-6 || lb < 1e-6 {
        return (false, 999.0, 0.0);
    }
    let ua = da.scale(1.0 / la);
    let ub = db.scale(1.0 / lb);
    if ua.dot(ub).abs() < min_cos {
        return (false, 999.0, 0.0);
    }
    let (r0, t0, _) = point_to_segment_radial_and_t(b0, a0, a1);
    let (r1, t1, _) = point_to_segment_radial_and_t(b1, a0, a1);
    let rad = r0.max(r1);
    if rad > max_radial {
        return (false, rad, 0.0);
    }
    let lo = 0.0_f64.max(t0.min(t1));
    let hi = la.min(t0.max(t1));
    let ov = hi - lo;
    (ov > 0.5, rad, ov)
}

/// Infinitesimal 6-DOF rigid-body twist `(omega, v)` in centroid-centered, 1-stud-scaled coordinates.
#[derive(Clone, Copy, Debug)]
pub struct Twist6 {
    pub omega: Vec3,
    pub vel: Vec3,
}

impl Twist6 {
    pub fn is_pure_translation(&self) -> bool {
        self.omega.len() < 1e-2 && self.vel.len() > 1e-3
    }
}

/// Build a scaled point-translation constraint row `[((p - center) / scale) x d, d]`.
#[inline]
pub fn row_point_dir(p: Vec3, center: Vec3, dir: Vec3) -> [f64; 6] {
    let r = p.sub(center).scale(1.0 / 20.0);
    let d = dir.norm();
    let rx_d = r.cross(d);
    [rx_d.x, rx_d.y, rx_d.z, d.x, d.y, d.z]
}

/// Build a pure rotational constraint row `[axis, 0]` (blocks angular velocity along `axis`).
#[inline]
pub fn row_rot_axis(axis: Vec3) -> [f64; 6] {
    let u = axis.norm();
    [u.x, u.y, u.z, 0.0, 0.0, 0.0]
}

/// Compute exact rank (0..=6) and nullspace basis of an `m x 6` constraint matrix
/// via Gauss-Jordan elimination with partial pivoting.
pub fn rank_and_nullspace_6(rows: &[[f64; 6]]) -> (usize, Vec<Twist6>) {
    if rows.is_empty() {
        let mut basis = Vec::with_capacity(6);
        for k in 0..6 {
            let mut v = [0.0; 6];
            v[k] = 1.0;
            basis.push(Twist6 {
                omega: Vec3::new(v[0], v[1], v[2]),
                vel: Vec3::new(v[3], v[4], v[5]),
            });
        }
        return (0, basis);
    }

    let mut mat = rows.to_vec();
    let m = mat.len();
    let mut pivot_cols: Vec<usize> = Vec::with_capacity(6);
    let mut r = 0usize;
    let eps = 1e-3;

    for c in 0..6 {
        if r >= m {
            break;
        }
        // Partial pivoting
        let mut best_row = r;
        let mut best_val = mat[r][c].abs();
        for i in (r + 1)..m {
            let v = mat[i][c].abs();
            if v > best_val {
                best_val = v;
                best_row = i;
            }
        }
        if best_val < eps {
            continue;
        }
        mat.swap(r, best_row);
        let piv = mat[r][c];
        for j in c..6 {
            mat[r][j] /= piv;
        }
        // Eliminate both above and below (RREF)
        for i in 0..m {
            if i == r {
                continue;
            }
            let factor = mat[i][c];
            if factor.abs() > 1e-12 {
                for j in c..6 {
                    mat[i][j] -= factor * mat[r][j];
                }
            }
        }
        pivot_cols.push(c);
        r += 1;
    }

    let rank = pivot_cols.len();
    let mut is_pivot = [false; 6];
    for &pc in &pivot_cols {
        is_pivot[pc] = true;
    }

    let mut nullspace = Vec::with_capacity(6 - rank);
    for free_c in 0..6 {
        if is_pivot[free_c] {
            continue;
        }
        let mut vec = [0.0; 6];
        vec[free_c] = 1.0;
        for (row_idx, &pc) in pivot_cols.iter().enumerate() {
            vec[pc] = -mat[row_idx][free_c];
        }
        let norm = vec.iter().map(|x| x * x).sum::<f64>().sqrt();
        if norm > 1e-9 {
            for x in &mut vec {
                *x /= norm;
            }
        }
        nullspace.push(Twist6 {
            omega: Vec3::new(vec[0], vec[1], vec[2]),
            vel: Vec3::new(vec[3], vec[4], vec[5]),
        });
    }

    (rank, nullspace)
}

/// Compute rank (0..=12) of an `m x 12` constraint matrix (used for 3-body triangle rigidity checks).
pub fn rank_12(rows: &[[f64; 12]]) -> usize {
    if rows.is_empty() {
        return 0;
    }
    let mut mat = rows.to_vec();
    let m = mat.len();
    let mut r = 0usize;
    let eps = 1e-3;

    for c in 0..12 {
        if r >= m {
            break;
        }
        let mut best_row = r;
        let mut best_val = mat[r][c].abs();
        for i in (r + 1)..m {
            let v = mat[i][c].abs();
            if v > best_val {
                best_val = v;
                best_row = i;
            }
        }
        if best_val < eps {
            continue;
        }
        mat.swap(r, best_row);
        let piv = mat[r][c];
        for j in c..12 {
            mat[r][j] /= piv;
        }
        for i in (r + 1)..m {
            let factor = mat[i][c];
            if factor.abs() > 1e-12 {
                for j in c..12 {
                    mat[i][j] -= factor * mat[r][j];
                }
            }
        }
        r += 1;
    }
    r
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_two_non_collinear_studs_lock_6dof() {
        let p1 = Vec3::new(0.0, 0.0, 0.0);
        let p2 = Vec3::new(20.0, 0.0, 0.0);
        let n = Vec3::new(0.0, -1.0, 0.0);
        let (e1, e2) = n.ortho_basis();
        let center = Vec3::new(10.0, 0.0, 0.0);

        // Single stud: rank 5, 1 rotational DOF around Y
        let mut rows1 = Vec::new();
        rows1.push(row_point_dir(p1, center, e1));
        rows1.push(row_point_dir(p1, center, e2));
        rows1.push(row_point_dir(p1, center, n));
        rows1.push(row_rot_axis(e1));
        rows1.push(row_rot_axis(e2));
        let (r1, ns1) = rank_and_nullspace_6(&rows1);
        assert_eq!(r1, 5);
        assert_eq!(ns1.len(), 1);
        assert!(!ns1[0].is_pure_translation());

        // Add second stud at p2: rank jumps to 6 (fully rigid weld!)
        rows1.push(row_point_dir(p2, center, e1));
        rows1.push(row_point_dir(p2, center, e2));
        rows1.push(row_point_dir(p2, center, n));
        let (r2, ns2) = rank_and_nullspace_6(&rows1);
        assert_eq!(r2, 6);
        assert!(ns2.is_empty());
    }

    #[test]
    fn test_axle_in_round_hole_has_spin_and_slide() {
        let p = Vec3::new(0.0, 0.0, 0.0);
        let u = Vec3::new(1.0, 0.0, 0.0);
        let (e1, e2) = u.ortho_basis();
        let rows = [
            row_point_dir(p, p, e1),
            row_point_dir(p, p, e2),
            row_rot_axis(e1),
            row_rot_axis(e2),
        ];
        let (r, ns) = rank_and_nullspace_6(&rows);
        assert_eq!(r, 4);
        assert_eq!(ns.len(), 2);
        assert!(ns.iter().any(|t| t.is_pure_translation()));
    }
}
