// Fast 3D LEGO LMSH v1 triangle-mesh collision auditor & shaded edge-lined renderer.
// Reads LMSH v1 .bin meshes + a simple text scene descriptor produced by inspect_all.py.
// Compile: g++ -O3 -fopenmp lego_inspector.cpp -o lego_inspector

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

struct Vec3 {
    float x, y, z;
};
static inline Vec3 operator+(Vec3 a, Vec3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
static inline Vec3 operator-(Vec3 a, Vec3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
static inline Vec3 operator*(Vec3 a, float s) { return {a.x * s, a.y * s, a.z * s}; }
static inline float dot(Vec3 a, Vec3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline Vec3 cross(Vec3 a, Vec3 b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
static inline float length(Vec3 a) { return std::sqrt(dot(a, a)); }
static inline Vec3 normalize(Vec3 a) {
    float l = length(a);
    return l > 1e-8f ? a * (1.0f / l) : Vec3{0, 1, 0};
}

struct AABB {
    Vec3 mn{1e30f, 1e30f, 1e30f};
    Vec3 mx{-1e30f, -1e30f, -1e30f};
    void expand(Vec3 p) {
        mn.x = std::min(mn.x, p.x); mn.y = std::min(mn.y, p.y); mn.z = std::min(mn.z, p.z);
        mx.x = std::max(mx.x, p.x); mx.y = std::max(mx.y, p.y); mx.z = std::max(mx.z, p.z);
    }
    bool overlaps(const AABB& o) const {
        return mn.x <= o.mx.x && mx.x >= o.mn.x &&
               mn.y <= o.mx.y && mx.y >= o.mn.y &&
               mn.z <= o.mx.z && mx.z >= o.mn.z;
    }
};

struct Mesh {
    std::vector<Vec3> pos;
    std::vector<Vec3> nrm;
    std::vector<uint32_t> idx;
    std::vector<Vec3> edges; // pairs: 2*k, 2*k+1
};

static bool load_lmsh(const std::string& path, Mesh& m) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return false;
    f.seekg(0, std::ios::end);
    size_t sz = (size_t)f.tellg();
    f.seekg(0, std::ios::beg);
    std::vector<uint8_t> buf(sz);
    f.read((char*)buf.data(), sz);
    if (sz < 48) return false;

    auto u32 = [&](size_t off) { uint32_t v; std::memcpy(&v, &buf[off], 4); return v; };
    auto f32 = [&](size_t off) { float v; std::memcpy(&v, &buf[off], 4); return v; };
    auto u16 = [&](size_t off) { uint16_t v; std::memcpy(&v, &buf[off], 2); return v; };

    if (u32(0) != 0x48534D4Cu) return false;
    uint32_t flags = u32(4);
    bool use_u32 = (flags & 1u) != 0;
    uint32_t vc = u32(8), ic = u32(12), ec = u32(16), pc = u32(20);
    float minX = f32(24), minY = f32(28), minZ = f32(32);
    float maxX = f32(36), maxY = f32(40), maxZ = f32(44);
    float sx = (maxX - minX) / 65535.0f;
    float sy = (maxY - minY) / 65535.0f;
    float szs = (maxZ - minZ) / 65535.0f;

    size_t off = 48 + pc * 4;
    m.pos.resize(vc);
    m.nrm.resize(vc);
    for (uint32_t i = 0; i < vc; ++i) {
        uint16_t qx = u16(off), qy = u16(off + 2), qz = u16(off + 4);
        int8_t nx = (int8_t)buf[off + 6], ny = (int8_t)buf[off + 7], nz = (int8_t)buf[off + 8];
        off += 12;
        m.pos[i] = {minX + qx * sx, minY + qy * sy, minZ + qz * szs};
        m.nrm[i] = normalize({nx / 127.0f, ny / 127.0f, nz / 127.0f});
    }
    m.idx.resize(ic);
    if (use_u32) {
        std::memcpy(m.idx.data(), &buf[off], ic * 4);
        off += ic * 4;
    } else {
        for (uint32_t i = 0; i < ic; ++i) m.idx[i] = u16(off + i * 2);
        off += ic * 2 + ((ic & 1u) ? 2 : 0);
    }
    m.edges.resize(ec * 2);
    for (uint32_t i = 0; i < ec; ++i) {
        m.edges[2 * i] = {minX + u16(off) * sx, minY + u16(off + 2) * sy, minZ + u16(off + 4) * szs};
        m.edges[2 * i + 1] = {minX + u16(off + 6) * sx, minY + u16(off + 8) * sy, minZ + u16(off + 10) * szs};
        off += 12;
    }
    return true;
}

struct Tri {
    Vec3 a, b, c;
    AABB box;
};

struct Instance {
    int id;
    std::string part_id;
    std::string submodel;
    std::string comment;
    uint8_t r, g, b;
    float m[16]; // column-major 4x4 LDraw world matrix
    std::vector<Tri> eroded_tris;
    AABB eroded_box;
    bool highlight = false;
};

static inline Vec3 xform_pt(const float m[16], Vec3 p) {
    return {
        m[0] * p.x + m[4] * p.y + m[8] * p.z + m[12],
        m[1] * p.x + m[5] * p.y + m[9] * p.z + m[13],
        m[2] * p.x + m[6] * p.y + m[10] * p.z + m[14],
    };
}
static inline Vec3 xform_dir(const float m[16], Vec3 v) {
    return {
        m[0] * v.x + m[4] * v.y + m[8] * v.z,
        m[1] * v.x + m[5] * v.y + m[9] * v.z,
        m[2] * v.x + m[6] * v.y + m[10] * v.z,
    };
}

// Segment vs triangle intersection (strict interior, avoids coplanar grazing)
static bool seg_tri_intersect(Vec3 p0, Vec3 p1, Vec3 v0, Vec3 v1, Vec3 v2, Vec3& hit) {
    Vec3 dir = p1 - p0;
    Vec3 e1 = v1 - v0, e2 = v2 - v0;
    Vec3 h = cross(dir, e2);
    float a = dot(e1, h);
    if (std::fabs(a) < 1e-6f) return false;
    float f = 1.0f / a;
    Vec3 s = p0 - v0;
    float u = f * dot(s, h);
    if (u <= 1e-4f || u >= 1.0f - 1e-4f) return false;
    Vec3 q = cross(s, e1);
    float v = f * dot(dir, q);
    if (v <= 1e-4f || u + v >= 1.0f - 1e-4f) return false;
    float t = f * dot(e2, q);
    if (t <= 1e-4f || t >= 1.0f - 1e-4f) return false;
    hit = p0 + dir * t;
    return true;
}

static bool tri_tri_intersect(const Tri& t1, const Tri& t2, Vec3& hit) {
    if (!t1.box.overlaps(t2.box)) return false;
    // Check edges of t1 against t2, and edges of t2 against t1
    if (seg_tri_intersect(t1.a, t1.b, t2.a, t2.b, t2.c, hit)) return true;
    if (seg_tri_intersect(t1.b, t1.c, t2.a, t2.b, t2.c, hit)) return true;
    if (seg_tri_intersect(t1.c, t1.a, t2.a, t2.b, t2.c, hit)) return true;
    if (seg_tri_intersect(t2.a, t2.b, t1.a, t1.b, t1.c, hit)) return true;
    if (seg_tri_intersect(t2.b, t2.c, t1.a, t1.b, t1.c, hit)) return true;
    if (seg_tri_intersect(t2.c, t2.a, t1.a, t1.b, t1.c, hit)) return true;
    return false;
}

struct RenderCam {
    std::string out_ppm;
    int W, H;
    Vec3 eye, target;
    float fov_deg;
};

static void render_scene(
    const RenderCam& cam,
    const std::vector<Instance>& insts,
    const std::unordered_map<std::string, Mesh>& meshes
) {
    const int W = cam.W, H = cam.H;
    std::vector<uint8_t> rgb(W * H * 3, 245);
    std::vector<float> zbuf(W * H, 1e30f);

    // Subtle studio gradient background
    for (int y = 0; y < H; ++y) {
        float t = (float)y / (float)H;
        uint8_t bg = (uint8_t)(248 - 22 * t);
        for (int x = 0; x < W; ++x) {
            int p = (y * W + x) * 3;
            rgb[p] = bg; rgb[p + 1] = bg; rgb[p + 2] = (uint8_t)std::min(255, (int)bg + 4);
        }
    }

    // LDraw world: +X right, -Y up, -Z front -> up vector is (0, -1, 0)
    Vec3 fwd = normalize(cam.target - cam.eye);
    Vec3 up_hint = {0.0f, -1.0f, 0.0f};
    if (std::fabs(dot(fwd, up_hint)) > 0.98f) up_hint = {0.0f, 0.0f, -1.0f};
    Vec3 right = normalize(cross(fwd, up_hint));
    Vec3 up = cross(right, fwd);

    float aspect = (float)W / (float)H;
    float tanHalf = std::tan(cam.fov_deg * 0.5f * 3.14159265f / 180.0f);
    float fx = (0.5f * W) / (tanHalf * aspect);
    float fy = (0.5f * H) / tanHalf;

    auto project = [&](Vec3 pw, float& sx, float& sy, float& depth) -> bool {
        Vec3 d = pw - cam.eye;
        depth = dot(d, fwd);
        if (depth <= 1.0f) return false;
        float vx = dot(d, right);
        float vy = dot(d, up);
        sx = 0.5f * W + (vx / depth) * fx;
        sy = 0.5f * H - (vy / depth) * fy;
        return true;
    };

    Vec3 light1 = normalize({-0.55f, -0.75f, -0.45f});
    Vec3 light2 = normalize({0.65f, -0.45f, 0.55f});

    for (const auto& inst : insts) {
        auto it = meshes.find(inst.part_id);
        if (it == meshes.end()) continue;
        const Mesh& m = it->second;

        uint8_t br = inst.highlight ? 255 : inst.r;
        uint8_t bg = inst.highlight ? 20 : inst.g;
        uint8_t bb = inst.highlight ? 190 : inst.b;

        for (size_t i = 0; i + 2 < m.idx.size(); i += 3) {
            Vec3 p0 = xform_pt(inst.m, m.pos[m.idx[i]]);
            Vec3 p1 = xform_pt(inst.m, m.pos[m.idx[i + 1]]);
            Vec3 p2 = xform_pt(inst.m, m.pos[m.idx[i + 2]]);
            float x0, y0, z0, x1, y1, z1, x2, y2, z2;
            if (!project(p0, x0, y0, z0) || !project(p1, x1, y1, z1) || !project(p2, x2, y2, z2))
                continue;

            int minx = std::max(0, (int)std::floor(std::min({x0, x1, x2})));
            int maxx = std::min(W - 1, (int)std::ceil(std::max({x0, x1, x2})));
            int miny = std::max(0, (int)std::floor(std::min({y0, y1, y2})));
            int maxy = std::min(H - 1, (int)std::ceil(std::max({y0, y1, y2})));
            if (minx > maxx || miny > maxy) continue;

            float area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
            if (std::fabs(area) < 1e-4f) continue;
            float invA = 1.0f / area;

            Vec3 fn = normalize(cross(p1 - p0, p2 - p0));
            // Flip normal toward camera so two-sided LDraw faces shade nicely
            if (dot(fn, cam.eye - p0) < 0.0f) fn = fn * -1.0f;
            float diff1 = std::max(0.0f, dot(fn, light1 * -1.0f));
            float diff2 = std::max(0.0f, dot(fn, light2 * -1.0f));
            float shade = std::min(1.15f, 0.36f + 0.58f * diff1 + 0.24f * diff2);
            uint8_t cr = (uint8_t)std::min(255.0f, br * shade);
            uint8_t cg = (uint8_t)std::min(255.0f, bg * shade);
            uint8_t cb = (uint8_t)std::min(255.0f, bb * shade);

            for (int y = miny; y <= maxy; ++y) {
                float py = y + 0.5f;
                for (int x = minx; x <= maxx; ++x) {
                    float px = x + 0.5f;
                    float w0 = ((x1 - px) * (y2 - py) - (x2 - px) * (y1 - py)) * invA;
                    float w1 = ((x2 - px) * (y0 - py) - (x0 - px) * (y2 - py)) * invA;
                    float w2 = 1.0f - w0 - w1;
                    if (w0 < -1e-4f || w1 < -1e-4f || w2 < -1e-4f) continue;
                    float z = w0 * z0 + w1 * z1 + w2 * z2;
                    int idx = y * W + x;
                    if (z < zbuf[idx]) {
                        zbuf[idx] = z;
                        rgb[idx * 3] = cr;
                        rgb[idx * 3 + 1] = cg;
                        rgb[idx * 3 + 2] = cb;
                    }
                }
            }
        }

        // Draw crisp dark LDraw edge lines with small depth bias
        for (size_t e = 0; e + 1 < m.edges.size(); e += 2) {
            Vec3 a = xform_pt(inst.m, m.edges[e]);
            Vec3 b = xform_pt(inst.m, m.edges[e + 1]);
            float x0, y0, z0, x1, y1, z1;
            if (!project(a, x0, y0, z0) || !project(b, x1, y1, z1)) continue;
            int steps = (int)std::ceil(std::max(std::fabs(x1 - x0), std::fabs(y1 - y0)));
            if (steps <= 0 || steps > 2000) continue;
            for (int s = 0; s <= steps; ++s) {
                float t = (float)s / (float)steps;
                int x = (int)std::round(x0 + (x1 - x0) * t);
                int y = (int)std::round(y0 + (y1 - y0) * t);
                if (x < 0 || x >= W || y < 0 || y >= H) continue;
                float z = z0 + (z1 - z0) * t - 1.2f;
                int idx = y * W + x;
                if (z < zbuf[idx]) {
                    rgb[idx * 3] = (uint8_t)(rgb[idx * 3] * 0.35f);
                    rgb[idx * 3 + 1] = (uint8_t)(rgb[idx * 3 + 1] * 0.35f);
                    rgb[idx * 3 + 2] = (uint8_t)(rgb[idx * 3 + 2] * 0.35f);
                }
            }
        }
    }

    std::ofstream out(cam.out_ppm, std::ios::binary);
    out << "P6\n" << W << " " << H << "\n255\n";
    out.write((const char*)rgb.data(), rgb.size());
}

int main(int argc, char** argv) {
    if (argc < 3) {
        std::cerr << "Usage: lego_inspector <parts_dir> <scene.txt> [--inset LDU]\n";
        return 1;
    }
    std::string parts_dir = argv[1];
    std::string scene_path = argv[2];
    float inset_ldu = 1.25f; // 0.50 mm inward erosion along vertex normals
    for (int i = 3; i < argc; ++i) {
        if (std::string(argv[i]) == "--inset" && i + 1 < argc) {
            inset_ldu = std::stof(argv[++i]);
        }
    }

    std::ifstream sf(scene_path);
    if (!sf) { std::cerr << "Cannot open scene: " << scene_path << "\n"; return 1; }

    std::vector<Instance> insts;
    std::vector<RenderCam> cams;
    bool do_collide = false;
    int min_tris = 4;

    std::string line;
    while (std::getline(sf, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream iss(line);
        std::string cmd;
        iss >> cmd;
        if (cmd == "COLLIDE") {
            do_collide = true;
            iss >> min_tris;
        } else if (cmd == "CAM") {
            RenderCam c;
            iss >> c.out_ppm >> c.W >> c.H >> c.eye.x >> c.eye.y >> c.eye.z >> c.target.x >> c.target.y >> c.target.z >> c.fov_deg;
            cams.push_back(c);
        } else if (cmd == "PART") {
            Instance inst;
            int r, g, b;
            iss >> inst.id >> inst.part_id >> inst.submodel >> r >> g >> b;
            inst.r = (uint8_t)r; inst.g = (uint8_t)g; inst.b = (uint8_t)b;
            for (int k = 0; k < 16; ++k) iss >> inst.m[k];
            std::getline(iss, inst.comment);
            if (!inst.comment.empty() && inst.comment[0] == ' ') inst.comment.erase(0, 1);
            insts.push_back(std::move(inst));
        }
    }

    std::unordered_map<std::string, Mesh> meshes;
    for (const auto& inst : insts) {
        if (meshes.count(inst.part_id)) continue;
        Mesh m;
        if (load_lmsh(parts_dir + "/" + inst.part_id + ".bin", m)) {
            meshes[inst.part_id] = std::move(m);
        }
    }

    if (do_collide) {
        // Build eroded world-space triangles per instance
        #pragma omp parallel for schedule(dynamic)
        for (int i = 0; i < (int)insts.size(); ++i) {
            auto& inst = insts[i];
            auto it = meshes.find(inst.part_id);
            if (it == meshes.end()) continue;
            const Mesh& m = it->second;
            // Average vertex normals for shared positions so sharp box corners shrink uniformly inward
            std::vector<Vec3> wpos(m.pos.size());
            std::vector<Vec3> wnrm(m.pos.size());
            for (size_t k = 0; k < m.pos.size(); ++k) {
                wpos[k] = xform_pt(inst.m, m.pos[k]);
                wnrm[k] = normalize(xform_dir(inst.m, m.nrm[k]));
            }
            // Compute centroid to ensure erosion always moves inward (never outward on inverted shells)
            AABB raw_box;
            for (auto& p : wpos) raw_box.expand(p);
            Vec3 center = (raw_box.mn + raw_box.mx) * 0.5f;
            float rx = (raw_box.mx.x - raw_box.mn.x) * 0.5f;
            float ry = (raw_box.mx.y - raw_box.mn.y) * 0.5f;
            float rz = (raw_box.mx.z - raw_box.mn.z) * 0.5f;
            float eff_inset = std::min(inset_ldu, 0.35f * std::min({rx, ry, rz}));

            inst.eroded_tris.reserve(m.idx.size() / 3);
            for (size_t k = 0; k + 2 < m.idx.size(); k += 3) {
                uint32_t i0 = m.idx[k], i1 = m.idx[k + 1], i2 = m.idx[k + 2];
                Vec3 p0 = wpos[i0], p1 = wpos[i1], p2 = wpos[i2];
                Vec3 fn = normalize(cross(p1 - p0, p2 - p0));
                Vec3 tc = (p0 + p1 + p2) * (1.0f / 3.0f);
                // Orient face normal outward from part centroid when unambiguous
                if (dot(fn, tc - center) < 0.0f) fn = fn * -1.0f;
                Vec3 q0 = p0 - fn * eff_inset;
                Vec3 q1 = p1 - fn * eff_inset;
                Vec3 q2 = p2 - fn * eff_inset;
                // Slightly pull vertices toward triangle center to avoid edge-grazing
                Vec3 qc = (q0 + q1 + q2) * (1.0f / 3.0f);
                q0 = q0 + (qc - q0) * 0.04f;
                q1 = q1 + (qc - q1) * 0.04f;
                q2 = q2 + (qc - q2) * 0.04f;
                Tri t{q0, q1, q2, {}};
                t.box.expand(q0); t.box.expand(q1); t.box.expand(q2);
                inst.eroded_box.expand(q0); inst.eroded_box.expand(q1); inst.eroded_box.expand(q2);
                inst.eroded_tris.push_back(t);
            }
        }

        struct Hit { int i, j, cnt; Vec3 avg; };
        std::vector<Hit> hits;
        #pragma omp parallel
        {
            std::vector<Hit> local_hits;
            #pragma omp for schedule(dynamic)
            for (int i = 0; i < (int)insts.size(); ++i) {
                if (insts[i].eroded_tris.empty()) continue;
                for (int j = i + 1; j < (int)insts.size(); ++j) {
                    if (insts[j].eroded_tris.empty()) continue;
                    if (!insts[i].eroded_box.overlaps(insts[j].eroded_box)) continue;
                    int cnt = 0;
                    Vec3 sum{0, 0, 0};
                    for (const auto& t1 : insts[i].eroded_tris) {
                        if (!t1.box.overlaps(insts[j].eroded_box)) continue;
                        for (const auto& t2 : insts[j].eroded_tris) {
                            Vec3 hp;
                            if (tri_tri_intersect(t1, t2, hp)) {
                                cnt++;
                                sum = sum + hp;
                                if (cnt >= 120) break;
                            }
                        }
                        if (cnt >= 120) break;
                    }
                    if (cnt >= min_tris) {
                        local_hits.push_back({i, j, cnt, sum * (1.0f / (float)cnt)});
                    }
                }
            }
            #pragma omp critical
            hits.insert(hits.end(), local_hits.begin(), local_hits.end());
        }

        std::sort(hits.begin(), hits.end(), [](const Hit& a, const Hit& b) { return a.cnt > b.cnt; });
        for (const auto& h : hits) {
            const auto& A = insts[h.i];
            const auto& B = insts[h.j];
            std::printf("CLASH\t%d\t%s:%s(%s)\t%s:%s(%s)\t%.1f,%.1f,%.1f\n",
                h.cnt,
                A.submodel.c_str(), A.part_id.c_str(), A.comment.c_str(),
                B.submodel.c_str(), B.part_id.c_str(), B.comment.c_str(),
                h.avg.x, h.avg.y, h.avg.z);
        }
    }

    for (const auto& cam : cams) {
        render_scene(cam, insts, meshes);
    }
    return 0;
}
