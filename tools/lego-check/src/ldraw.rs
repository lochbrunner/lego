//! Native LDraw `.mpd`/`.ldr` parser, `.dat` primitive port extractor, and shared `ldraw_ports.json` loader.

use std::collections::{HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::RwLock;

use crate::json::{parse_json, JsonValue};
use crate::math::{to_world, Mat3, Vec3};

#[derive(Clone, Debug)]
pub struct PlacedPart {
    pub idx: usize,
    pub submodel: String,
    pub part: String,
    #[allow(dead_code)]
    pub color: i32,
    pub pos: Vec3,
    pub rot: Mat3,
    pub comment: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum HoleKind {
    Pin,
    Axle,
}

#[derive(Clone, Copy, Debug)]
pub struct StudPort {
    pub pos: Vec3,
    pub up: Vec3,
    pub is_open: bool,
}

#[derive(Clone, Copy, Debug)]
pub struct HolePort {
    pub p0: Vec3,
    pub p1: Vec3,
    #[allow(dead_code)]
    pub axis: Vec3,
    pub kind: HoleKind,
    #[allow(dead_code)]
    pub length: f64,
}

#[derive(Clone, Debug)]
pub struct PinSeg {
    pub center: Vec3,
    pub axis: Vec3,
    pub half_len: f64,
    pub label: String,
}

#[derive(Clone, Copy, Debug)]
pub struct Segment {
    pub p0: Vec3,
    pub p1: Vec3,
}

#[derive(Clone, Copy, Debug)]
pub struct BarSeg {
    pub p0: Vec3,
    pub p1: Vec3,
    pub structural: bool,
}

#[derive(Clone, Debug)]
pub struct GearSpec {
    pub kind: String,
    pub radius: f64,
    pub axis: Vec3,
}

#[derive(Clone, Debug)]
pub struct AntiStudSpec {
    pub y_bot: f64,
    pub valid_xz: Vec<(f64, f64)>,
    pub stepped_xyz: Vec<(f64, f64, f64)>,
    pub hx: f64,
    pub hz: f64,
    pub is_round_1x1: bool,
    pub x_bounds: Option<(f64, f64)>,
    pub z_bounds: Option<(f64, f64)>,
}

#[derive(Clone, Debug)]
pub struct MpdEntry {
    pub color: i32,
    pub pos: Vec3,
    pub rot: Mat3,
    pub target: String,
    pub comment: String,
}

#[derive(Clone, Debug)]
pub struct MpdDoc {
    pub root_name: String,
    pub blocks: HashMap<String, Vec<MpdEntry>>,
}

impl MpdDoc {
    pub fn parse_file(path: &Path) -> Result<Self, String> {
        let text = fs::read_to_string(path)
            .map_err(|e| format!("Failed to read MPD {}: {}", path.display(), e))?;
        Self::parse_str(&text, path.file_name().and_then(|s| s.to_str()).unwrap_or("model.mpd"))
    }

    pub fn parse_str(text: &str, default_name: &str) -> Result<Self, String> {
        let mut blocks: HashMap<String, Vec<MpdEntry>> = HashMap::new();
        let mut cur: Option<String> = None;
        let mut first: Option<String> = None;
        let mut prev_comment = String::new();

        for raw in text.lines() {
            let s = raw.trim();
            if s.is_empty() {
                continue;
            }
            if s.as_bytes()
                .get(..7)
                .is_some_and(|b| b.eq_ignore_ascii_case(b"0 FILE "))
            {
                let name = s[7..].trim().to_ascii_lowercase().replace('\\', "/");
                if first.is_none() {
                    first = Some(name.clone());
                }
                blocks.entry(name.clone()).or_default();
                cur = Some(name);
                prev_comment.clear();
            } else if s.eq_ignore_ascii_case("0 NOFILE") {
                cur = None;
                prev_comment.clear();
            } else if let Some(rest) = s.strip_prefix("0 //") {
                prev_comment = rest.trim().to_string();
            } else if s.starts_with("1 ") {
                if cur.is_none() {
                    let fallback = default_name.to_ascii_lowercase();
                    if first.is_none() {
                        first = Some(fallback.clone());
                    }
                    blocks.entry(fallback.clone()).or_default();
                    cur = Some(fallback);
                }
                let toks: Vec<&str> = s.split_whitespace().collect();
                if toks.len() >= 15 {
                    let color = toks[1].parse::<i32>().unwrap_or(16);
                    let f = |i: usize| toks[i].parse::<f64>().unwrap_or(0.0);
                    let pos = Vec3::new(f(2), f(3), f(4));
                    let rot = Mat3([
                        [f(5), f(6), f(7)],
                        [f(8), f(9), f(10)],
                        [f(11), f(12), f(13)],
                    ]);
                    let target = toks[14..].join(" ").to_ascii_lowercase().replace('\\', "/");
                    if let Some(ref cname) = cur {
                        blocks.get_mut(cname).unwrap().push(MpdEntry {
                            color,
                            pos,
                            rot,
                            target,
                            comment: std::mem::take(&mut prev_comment),
                        });
                    }
                }
            }
        }

        let root_name = first.ok_or_else(|| "Empty MPD document".to_string())?;
        Ok(MpdDoc { root_name, blocks })
    }

    pub fn flatten(&self) -> Vec<PlacedPart> {
        let mut placed = Vec::new();
        let root_sub = self.root_name.trim_end_matches(".ldr").to_string();
        self.flatten_rec(&self.root_name, Vec3::ZERO, Mat3::IDENTITY, &root_sub, &mut placed, 0);
        placed
    }

    fn flatten_rec(
        &self,
        name: &str,
        p0: Vec3,
        r0: Mat3,
        cur_sub: &str,
        out: &mut Vec<PlacedPart>,
        depth: usize,
    ) {
        if depth > 24 {
            return;
        }
        let Some(entries) = self.blocks.get(name) else {
            return;
        };
        for e in entries {
            let wp = to_world(p0, r0, e.pos);
            let wr = r0.mul(e.rot);
            if self.blocks.contains_key(&e.target) {
                let sub = e.target.trim_end_matches(".ldr");
                self.flatten_rec(&e.target, wp, wr, sub, out, depth + 1);
            } else {
                let part = e.target.trim_end_matches(".dat").to_string();
                out.push(PlacedPart {
                    idx: out.len(),
                    submodel: cur_sub.to_string(),
                    part,
                    color: e.color,
                    pos: wp,
                    rot: wr,
                    comment: e.comment.clone(),
                });
            }
        }
    }
}

pub struct PortDb {
    pub ldraw_dir: PathBuf,
    pub pin_only_parts: HashSet<String>,
    pub explicit_studs: HashMap<String, Vec<StudPort>>,
    pub explicit_holes: HashMap<String, Vec<HolePort>>,
    pub pin_segments: HashMap<String, Vec<PinSeg>>,
    pub axle_segments: HashMap<String, Segment>,
    pub multi_axle_segments: HashMap<String, Vec<Segment>>,
    pub axle_required_parts: HashSet<String>,
    pub bar_segments: HashMap<String, Vec<BarSeg>>,
    pub clip_jaws: HashMap<String, Vec<Segment>>,
    pub bar_sockets: HashMap<String, Vec<Segment>>,
    pub tire_parts: HashSet<String>,
    pub rim_parts: HashSet<String>,
    pub valid_tire_rim: HashSet<(String, String)>,
    pub gear_specs: HashMap<String, GearSpec>,
    pub antistud_specs: HashMap<String, AntiStudSpec>,
    file_cache: RwLock<HashMap<String, Option<PathBuf>>>,
    raw_feat_cache: RwLock<HashMap<String, (Vec<StudPort>, Vec<(Vec3, Vec3, HoleKind)>)>>,
    ports_cache: RwLock<HashMap<String, (Vec<StudPort>, Vec<HolePort>)>>,
}

fn j_vec3(v: &JsonValue) -> Result<Vec3, String> {
    let a = v.as_arr().ok_or("Expected [x,y,z] array")?;
    if a.len() < 3 {
        return Err("Expected 3 numbers in vec3".into());
    }
    Ok(Vec3::new(
        a[0].as_f64().ok_or("vec3[0]")?,
        a[1].as_f64().ok_or("vec3[1]")?,
        a[2].as_f64().ok_or("vec3[2]")?,
    ))
}

fn is_pin_hole_prim(base: &str) -> bool {
    matches!(
        base,
        "peghole.dat"
            | "connhole.dat" | "connhol2.dat" | "connhol3.dat" | "connhol4.dat"
            | "connhol5.dat" | "connhol6.dat" | "connhol7.dat" | "connhol8.dat"
            | "connhol9.dat" | "connhol10.dat" | "connhol11.dat" | "connhol12.dat"
            | "connhol13.dat" | "connhol14.dat" | "connhol15.dat" | "connhol16.dat"
            | "connhol17.dat"
            | "npeghole.dat" | "npeghol2.dat" | "npeghol3.dat" | "npeghol4.dat"
            | "npeghol5.dat" | "npeghol6.dat" | "npeghol7.dat" | "npeghol8.dat"
            | "npeghol9.dat" | "npeghol10.dat" | "npeghol11.dat" | "npeghol12.dat"
            | "npeghol13.dat" | "npeghol14.dat" | "npeghol15.dat" | "npeghol16.dat"
            | "npeghol17.dat" | "npeghol18.dat" | "npeghol19.dat"
    )
}

fn is_axle_hole_prim(base: &str) -> bool {
    matches!(
        base,
        "axlehole.dat"
            | "axlehol2.dat" | "axlehol3.dat" | "axlehol4.dat" | "axlehol5.dat"
            | "axlehol6.dat" | "axlehol7.dat" | "axlehol8.dat" | "axlehol9.dat"
            | "axl2hole.dat" | "axl2hol2.dat" | "axl2hol3.dat" | "axl2hol8.dat"
            | "axl2hol9.dat"
            | "axl3hole.dat" | "axl3hol2.dat" | "axl3hol3.dat" | "axl3hol6.dat"
            | "axl3hol8.dat" | "axl3hol9.dat"
            | "axl4hol2.dat"
    )
}

fn is_solid_stud_prim(base: &str) -> bool {
    matches!(base, "stud.dat" | "stud10.dat" | "stud15.dat")
}

fn is_open_stud_prim(base: &str) -> bool {
    matches!(base, "stud2.dat" | "stud2a.dat" | "stud3.dat")
}

impl PortDb {
    pub fn load(ports_json_path: &Path, ldraw_dir: PathBuf) -> Result<Self, String> {
        let raw = fs::read_to_string(ports_json_path)
            .map_err(|e| format!("Failed to read {}: {}", ports_json_path.display(), e))?;
        let root = parse_json(&raw)?;

        let str_set = |key: &str| -> HashSet<String> {
            root.get(key)
                .and_then(|v| v.as_arr())
                .map(|a| a.iter().filter_map(|x| x.as_str().map(str::to_string)).collect())
                .unwrap_or_default()
        };

        let mut explicit_studs: HashMap<String, Vec<StudPort>> = HashMap::new();
        if let Some(obj) = root.get("explicit_studs").and_then(|v| v.as_obj()) {
            for (k, v) in obj {
                let mut list = Vec::new();
                for item in v.as_arr().unwrap_or(&[]) {
                    list.push(StudPort {
                        pos: j_vec3(item.get("pos").ok_or("stud.pos")?)?,
                        up: j_vec3(item.get("up").ok_or("stud.up")?)?,
                        is_open: item.get("is_open").and_then(|x| x.as_bool()).unwrap_or(false),
                    });
                }
                explicit_studs.insert(k.clone(), list);
            }
        }

        let mut explicit_holes: HashMap<String, Vec<HolePort>> = HashMap::new();
        if let Some(obj) = root.get("explicit_holes").and_then(|v| v.as_obj()) {
            for (k, v) in obj {
                let mut list = Vec::new();
                for item in v.as_arr().unwrap_or(&[]) {
                    let p0 = j_vec3(item.get("p0").ok_or("hole.p0")?)?;
                    let p1 = j_vec3(item.get("p1").ok_or("hole.p1")?)?;
                    let d = p1.sub(p0);
                    let length = d.len();
                    let kind = match item.get("kind").and_then(|x| x.as_str()) {
                        Some("axle") => HoleKind::Axle,
                        _ => HoleKind::Pin,
                    };
                    list.push(HolePort {
                        p0,
                        p1,
                        axis: d.norm(),
                        kind,
                        length,
                    });
                }
                explicit_holes.insert(k.clone(), list);
            }
        }

        let mut pin_segments: HashMap<String, Vec<PinSeg>> = HashMap::new();
        if let Some(obj) = root.get("pin_segments").and_then(|v| v.as_obj()) {
            for (k, v) in obj {
                let mut list = Vec::new();
                for item in v.as_arr().unwrap_or(&[]) {
                    list.push(PinSeg {
                        center: j_vec3(item.get("center").ok_or("pin.center")?)?,
                        axis: j_vec3(item.get("axis").ok_or("pin.axis")?)?,
                        half_len: item.get("half_len").and_then(|x| x.as_f64()).unwrap_or(9.0),
                        label: item
                            .get("label")
                            .and_then(|x| x.as_str())
                            .unwrap_or("pin")
                            .to_string(),
                    });
                }
                pin_segments.insert(k.clone(), list);
            }
        }

        let mut axle_segments: HashMap<String, Segment> = HashMap::new();
        if let Some(obj) = root.get("axle_segments").and_then(|v| v.as_obj()) {
            for (k, v) in obj {
                axle_segments.insert(
                    k.clone(),
                    Segment {
                        p0: j_vec3(v.get("p0").ok_or("axle.p0")?)?,
                        p1: j_vec3(v.get("p1").ok_or("axle.p1")?)?,
                    },
                );
            }
        }

        let parse_seg_list_map = |key: &str| -> Result<HashMap<String, Vec<Segment>>, String> {
            let mut out = HashMap::new();
            if let Some(obj) = root.get(key).and_then(|v| v.as_obj()) {
                for (k, v) in obj {
                    let mut list = Vec::new();
                    for item in v.as_arr().unwrap_or(&[]) {
                        list.push(Segment {
                            p0: j_vec3(item.get("p0").ok_or("seg.p0")?)?,
                            p1: j_vec3(item.get("p1").ok_or("seg.p1")?)?,
                        });
                    }
                    out.insert(k.clone(), list);
                }
            }
            Ok(out)
        };

        let multi_axle_segments = parse_seg_list_map("multi_axle_segments")?;
        let clip_jaws = parse_seg_list_map("clip_jaws")?;
        let bar_sockets = parse_seg_list_map("bar_sockets")?;

        let mut bar_segments: HashMap<String, Vec<BarSeg>> = HashMap::new();
        if let Some(obj) = root.get("bar_segments").and_then(|v| v.as_obj()) {
            for (k, v) in obj {
                let mut list = Vec::new();
                for item in v.as_arr().unwrap_or(&[]) {
                    list.push(BarSeg {
                        p0: j_vec3(item.get("p0").ok_or("bar.p0")?)?,
                        p1: j_vec3(item.get("p1").ok_or("bar.p1")?)?,
                        structural: item.get("structural").and_then(|x| x.as_bool()).unwrap_or(false),
                    });
                }
                bar_segments.insert(k.clone(), list);
            }
        }

        let mut valid_tire_rim: HashSet<(String, String)> = HashSet::new();
        if let Some(arr) = root.get("valid_tire_rim").and_then(|v| v.as_arr()) {
            for pair in arr {
                if let Some(pa) = pair.as_arr() {
                    if pa.len() >= 2 {
                        if let (Some(t), Some(r)) = (pa[0].as_str(), pa[1].as_str()) {
                            valid_tire_rim.insert((t.to_string(), r.to_string()));
                        }
                    }
                }
            }
        }

        let mut gear_specs: HashMap<String, GearSpec> = HashMap::new();
        if let Some(obj) = root.get("gear_specs").and_then(|v| v.as_obj()) {
            for (k, v) in obj {
                gear_specs.insert(
                    k.clone(),
                    GearSpec {
                        kind: v.get("kind").and_then(|x| x.as_str()).unwrap_or("spur").to_string(),
                        radius: v.get("radius").and_then(|x| x.as_f64()).unwrap_or(20.0),
                        axis: j_vec3(v.get("axis").ok_or("gear.axis")?)?,
                    },
                );
            }
        }

        let mut antistud_specs: HashMap<String, AntiStudSpec> = HashMap::new();
        if let Some(obj) = root.get("antistud_specs").and_then(|v| v.as_obj()) {
            for (k, v) in obj {
                let mut valid_xz = Vec::new();
                for pt in v.get("valid_xz").and_then(|x| x.as_arr()).unwrap_or(&[]) {
                    if let Some(pa) = pt.as_arr() {
                        if pa.len() >= 2 {
                            valid_xz.push((
                                pa[0].as_f64().unwrap_or(0.0),
                                pa[1].as_f64().unwrap_or(0.0),
                            ));
                        }
                    }
                }
                let mut stepped_xyz = Vec::new();
                for pt in v.get("stepped_xyz").and_then(|x| x.as_arr()).unwrap_or(&[]) {
                    if let Some(pa) = pt.as_arr() {
                        if pa.len() >= 3 {
                            stepped_xyz.push((
                                pa[0].as_f64().unwrap_or(0.0),
                                pa[1].as_f64().unwrap_or(0.0),
                                pa[2].as_f64().unwrap_or(0.0),
                            ));
                        }
                    }
                }
                let parse_pair = |key: &str| -> Option<(f64, f64)> {
                    let a = v.get(key)?.as_arr()?;
                    if a.len() >= 2 {
                        Some((a[0].as_f64()?, a[1].as_f64()?))
                    } else {
                        None
                    }
                };
                antistud_specs.insert(
                    k.clone(),
                    AntiStudSpec {
                        y_bot: v.get("y_bot").and_then(|x| x.as_f64()).unwrap_or(8.0),
                        valid_xz,
                        stepped_xyz,
                        hx: v.get("hx").and_then(|x| x.as_f64()).unwrap_or(10.0),
                        hz: v.get("hz").and_then(|x| x.as_f64()).unwrap_or(10.0),
                        is_round_1x1: v
                            .get("is_round_1x1")
                            .and_then(|x| x.as_bool())
                            .unwrap_or(false),
                        x_bounds: parse_pair("x_bounds"),
                        z_bounds: parse_pair("z_bounds"),
                    },
                );
            }
        }

        Ok(PortDb {
            ldraw_dir,
            pin_only_parts: str_set("pin_only_parts"),
            explicit_studs,
            explicit_holes,
            pin_segments,
            axle_segments,
            multi_axle_segments,
            axle_required_parts: str_set("axle_required_parts"),
            bar_segments,
            clip_jaws,
            bar_sockets,
            tire_parts: str_set("tire_parts"),
            rim_parts: str_set("rim_parts"),
            valid_tire_rim,
            gear_specs,
            antistud_specs,
            file_cache: RwLock::new(HashMap::new()),
            raw_feat_cache: RwLock::new(HashMap::new()),
            ports_cache: RwLock::new(HashMap::new()),
        })
    }

    fn find_ldraw_file(&self, name: &str) -> Option<PathBuf> {
        let key = name.to_ascii_lowercase().replace('\\', "/");
        if let Some(hit) = self.file_cache.read().unwrap().get(&key) {
            return hit.clone();
        }
        let mut found = None;
        for sub in ["parts", "p", "parts/s", "p/48", "p/8"] {
            let p = self.ldraw_dir.join(sub).join(&key);
            if p.exists() {
                found = Some(p);
                break;
            }
        }
        self.file_cache.write().unwrap().insert(key, found.clone());
        found
    }

    fn extract_raw_features(
        &self,
        name: &str,
        depth: usize,
    ) -> (Vec<StudPort>, Vec<(Vec3, Vec3, HoleKind)>) {
        let key = name.to_ascii_lowercase().replace('\\', "/");
        if let Some(hit) = self.raw_feat_cache.read().unwrap().get(&key) {
            return hit.clone();
        }
        if depth > 14 {
            return (Vec::new(), Vec::new());
        }

        let base = key.rsplit('/').next().unwrap_or(&key);
        let mut studs = Vec::new();
        let mut holes = Vec::new();

        if base == "stug10-2x2.dat" {
            for &sx in &[-10.0, 10.0] {
                for &sz in &[-10.0, 10.0] {
                    studs.push(StudPort {
                        pos: Vec3::new(sx, 0.0, sz),
                        up: Vec3::new(0.0, -1.0, 0.0),
                        is_open: false,
                    });
                }
            }
            self.raw_feat_cache.write().unwrap().insert(key, (studs.clone(), holes.clone()));
            return (studs, holes);
        }
        if base == "stug-2x1.dat" {
            for &sz in &[-10.0, 10.0] {
                studs.push(StudPort {
                    pos: Vec3::new(0.0, 0.0, sz),
                    up: Vec3::new(0.0, -1.0, 0.0),
                    is_open: false,
                });
            }
            self.raw_feat_cache.write().unwrap().insert(key, (studs.clone(), holes.clone()));
            return (studs, holes);
        }
        if is_solid_stud_prim(base) {
            studs.push(StudPort {
                pos: Vec3::ZERO,
                up: Vec3::new(0.0, -1.0, 0.0),
                is_open: false,
            });
            self.raw_feat_cache.write().unwrap().insert(key, (studs.clone(), holes.clone()));
            return (studs, holes);
        }
        if is_open_stud_prim(base) {
            studs.push(StudPort {
                pos: Vec3::ZERO,
                up: Vec3::new(0.0, -1.0, 0.0),
                is_open: true,
            });
            self.raw_feat_cache.write().unwrap().insert(key, (studs.clone(), holes.clone()));
            return (studs, holes);
        }
        if is_pin_hole_prim(base) {
            holes.push((Vec3::ZERO, Vec3::new(0.0, 1.0, 0.0), HoleKind::Pin));
            self.raw_feat_cache.write().unwrap().insert(key, (studs.clone(), holes.clone()));
            return (studs, holes);
        }
        if is_axle_hole_prim(base) {
            holes.push((Vec3::ZERO, Vec3::new(0.0, 1.0, 0.0), HoleKind::Axle));
            self.raw_feat_cache.write().unwrap().insert(key, (studs.clone(), holes.clone()));
            return (studs, holes);
        }

        let Some(fp) = self.find_ldraw_file(&key) else {
            self.raw_feat_cache.write().unwrap().insert(key, (studs.clone(), holes.clone()));
            return (studs, holes);
        };

        if let Ok(content) = fs::read_to_string(&fp) {
            for line in content.lines() {
                let toks: Vec<&str> = line.split_whitespace().collect();
                if toks.len() >= 15 && toks[0] == "1" {
                    let f = |i: usize| toks[i].parse::<f64>().unwrap_or(0.0);
                    let pos = Vec3::new(f(2), f(3), f(4));
                    let m = Mat3([
                        [f(5), f(6), f(7)],
                        [f(8), f(9), f(10)],
                        [f(11), f(12), f(13)],
                    ]);
                    let sub_ref = toks[14..].join(" ");
                    let (sub_s, sub_h) = self.extract_raw_features(&sub_ref, depth + 1);
                    if !(base.starts_with("stud3") || base.starts_with("stud4")) {
                        for sp in sub_s {
                            studs.push(StudPort {
                                pos: pos.add(m.mul_vec(sp.pos)),
                                up: m.mul_vec(sp.up).norm(),
                                is_open: sp.is_open,
                            });
                        }
                    }
                    for (hp, hd, hk) in sub_h {
                        holes.push((pos.add(m.mul_vec(hp)), m.mul_vec(hd).norm(), hk));
                    }
                }
            }
        }

        self.raw_feat_cache.write().unwrap().insert(key, (studs.clone(), holes.clone()));
        (studs, holes)
    }

    pub fn get_part_ports(&self, part_id: &str) -> (Vec<StudPort>, Vec<HolePort>) {
        let pid = part_id.to_ascii_lowercase().trim_end_matches(".dat").to_string();
        if let Some(hit) = self.ports_cache.read().unwrap().get(&pid) {
            return hit.clone();
        }

        let (raw_studs, raw_holes) = self.extract_raw_features(&format!("{}.dat", pid), 0);
        let mut studs: Vec<StudPort> = Vec::new();
        for sp in raw_studs
            .into_iter()
            .chain(self.explicit_studs.get(&pid).cloned().unwrap_or_default())
        {
            if !studs
                .iter()
                .any(|e| sp.pos.dist(e.pos) < 0.5 && sp.up.dot(e.up) > 0.95)
            {
                studs.push(sp);
            }
        }

        let mut holes: Vec<HolePort> = Vec::new();
        if let Some(exp) = self.explicit_holes.get(&pid) {
            holes.extend_from_slice(exp);
        } else if !self.pin_only_parts.contains(&pid) {
            let mut used = vec![false; raw_holes.len()];
            for i in 0..raw_holes.len() {
                if used[i] {
                    continue;
                }
                used[i] = true;
                let (hp, hd, hk) = raw_holes[i];
                let mut cluster = vec![hp];
                for j in (i + 1)..raw_holes.len() {
                    if used[j] || raw_holes[j].2 != hk {
                        continue;
                    }
                    let (hp2, hd2, _) = raw_holes[j];
                    if hd.dot(hd2).abs() < 0.98 {
                        continue;
                    }
                    let dv = hp2.sub(hp);
                    let along = dv.dot(hd);
                    let rad = (dv.len_sq() - along * along).max(0.0).sqrt();
                    if rad < 1.5 && along.abs() <= 22.0 {
                        used[j] = true;
                        cluster.push(hp2);
                    }
                }
                let mut t_min = f64::INFINITY;
                let mut t_max = f64::NEG_INFINITY;
                for c in cluster {
                    let t = c.sub(hp).dot(hd);
                    if t < t_min {
                        t_min = t;
                    }
                    if t > t_max {
                        t_max = t;
                    }
                }
                if t_max - t_min < 2.0 {
                    t_min -= 10.0;
                    t_max += 10.0;
                }
                let p0 = hp.add(hd.scale(t_min));
                let p1 = hp.add(hd.scale(t_max));
                holes.push(HolePort {
                    p0,
                    p1,
                    axis: hd,
                    kind: hk,
                    length: t_max - t_min,
                });
            }
        }

        self.ports_cache
            .write()
            .unwrap()
            .insert(pid, (studs.clone(), holes.clone()));
        (studs, holes)
    }

    /// Pre-warm port cache for all unique parts in a list (enables lock-free reads across threads).
    pub fn prewarm(&self, parts: &[PlacedPart]) {
        let mut seen: HashSet<&str> = HashSet::new();
        for p in parts {
            if seen.insert(p.part.as_str()) {
                let _ = self.get_part_ports(&p.part);
            }
        }
    }
}
