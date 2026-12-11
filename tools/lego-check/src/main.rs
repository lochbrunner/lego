mod joints;
mod json;
mod ldraw;
mod math;
mod shake;

use std::collections::HashSet;
use std::env;
use std::fs;
use std::path::PathBuf;
use std::process::ExitCode;
use std::thread;
use std::time::Instant;

use joints::{analyze_connections, Severity};
use json::{json_escape, parse_json};
use ldraw::{MpdDoc, PlacedPart, PortDb};
use shake::{extract_declared_mobile_submodels, run_tree_shake, ClusterStatus};

fn default_ldraw_dir() -> PathBuf {
    if let Ok(v) = env::var("LDRAW_DIR") {
        return PathBuf::from(v);
    }
    if let Ok(h) = env::var("HOME") {
        return PathBuf::from(h).join("ldraw");
    }
    PathBuf::from("ldraw")
}

fn default_ports_path() -> PathBuf {
    let local = PathBuf::from("data/ldraw_ports.json");
    if local.exists() {
        return local;
    }
    if let Ok(exe) = env::current_exe() {
        for anc in exe.ancestors() {
            let cand = anc.join("data/ldraw_ports.json");
            if cand.exists() {
                return cand;
            }
        }
    }
    local
}

fn print_usage() {
    eprintln!(
        "lego-check — Fast Rust 6-DOF LEGO structural tree-shaker & connection verifier\n\n\
         Usage:\n  \
           lego-check shake <model.mpd>... [--rig <rig.json>] [--ldraw-dir <dir>] [--ports <json>] [--strict] [--verbose] [--json]\n  \
           lego-check check <model.mpd>... [--ldraw-dir <dir>] [--ports <json>] [--strict-rigidity] [--verbose]\n  \
           lego-check shake-steps <model.mpd> --steps <steps.json> [--ldraw-dir <dir>] [--ports <json>]\n"
    );
}

fn cmd_shake(args: &[String]) -> ExitCode {
    let mut models: Vec<PathBuf> = Vec::new();
    let mut rig_path: Option<PathBuf> = None;
    let mut ldraw_dir = default_ldraw_dir();
    let mut ports_path = default_ports_path();
    let mut strict = false;
    let mut verbose = false;
    let mut json_out = false;

    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--rig" if i + 1 < args.len() => {
                rig_path = Some(PathBuf::from(&args[i + 1]));
                i += 2;
            }
            "--ldraw-dir" if i + 1 < args.len() => {
                ldraw_dir = PathBuf::from(&args[i + 1]);
                i += 2;
            }
            "--ports" if i + 1 < args.len() => {
                ports_path = PathBuf::from(&args[i + 1]);
                i += 2;
            }
            "--strict" => {
                strict = true;
                i += 1;
            }
            "--verbose" | "-v" => {
                verbose = true;
                i += 1;
            }
            "--json" => {
                json_out = true;
                i += 1;
            }
            s if s.starts_with('-') => {
                eprintln!("Unknown option: {}", s);
                return ExitCode::from(2);
            }
            s => {
                models.push(PathBuf::from(s));
                i += 1;
            }
        }
    }

    if models.is_empty() {
        print_usage();
        return ExitCode::from(2);
    }

    let db = match PortDb::load(&ports_path, ldraw_dir) {
        Ok(d) => d,
        Err(e) => {
            eprintln!("ERROR: {}", e);
            return ExitCode::from(1);
        }
    };

    let declared_mobile: Option<HashSet<String>> = match rig_path {
        Some(ref rp) => match fs::read_to_string(rp).and_then(|s| {
            parse_json(&s).map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))
        }) {
            Ok(jv) => Some(extract_declared_mobile_submodels(&jv)),
            Err(e) => {
                eprintln!("ERROR reading rig {}: {}", rp.display(), e);
                return ExitCode::from(1);
            }
        },
        None => None,
    };

    let mut total_hard = 0usize;
    let mut total_adv = 0usize;
    let mut json_entries: Vec<String> = Vec::new();

    for mpath in &models {
        let t0 = Instant::now();
        let doc = match MpdDoc::parse_file(mpath) {
            Ok(d) => d,
            Err(e) => {
                eprintln!("ERROR: {}", e);
                return ExitCode::from(1);
            }
        };
        let parts = doc.flatten();
        let mname = mpath
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("model.mpd");
        let is_impl = mname.starts_with("impl_");
        let audit = analyze_connections(&parts, &db, mname, is_impl, strict);
        let shake_rep = run_tree_shake(&parts, &audit, &db, declared_mobile.as_ref());
        let dt_ms = t0.elapsed().as_secs_f64() * 1000.0;

        let hard = shake_rep.hard_loose();
        let adv = shake_rep.advisories();
        let declared_cnt = shake_rep
            .clusters
            .iter()
            .filter(|c| {
                matches!(
                    c.status,
                    ClusterStatus::DeclaredKinematic | ClusterStatus::IntentionalSpinner
                )
            })
            .count();
        let cargo_cnt = shake_rep
            .clusters
            .iter()
            .filter(|c| c.status == ClusterStatus::GravityCargo)
            .count();
        total_hard += hard.len();
        total_adv += adv.len();

        if json_out {
            let mut cl_json = Vec::new();
            for c in &shake_rep.clusters {
                if !verbose
                    && matches!(
                        c.status,
                        ClusterStatus::GroundedRoot
                            | ClusterStatus::DeclaredKinematic
                            | ClusterStatus::IntentionalSpinner
                            | ClusterStatus::GravityCargo
                    )
                {
                    continue;
                }
                cl_json.push(format!(
                    "{{\"status\":{},\"parts\":{},\"submodels\":[{}],\"free_rot\":{},\"free_trans\":{},\"joints\":{},\"sample\":[{}]}}",
                    json_escape(&format!("{:?}", c.status)),
                    c.parts.len(),
                    c.submodels.iter().map(|s| json_escape(s)).collect::<Vec<_>>().join(","),
                    c.free_rot_dofs,
                    c.free_trans_dofs,
                    json_escape(&c.joint_summary),
                    c.sample_parts.iter().map(|s| json_escape(s)).collect::<Vec<_>>().join(",")
                ));
            }
            json_entries.push(format!(
                "{{\"model\":{},\"parts\":{},\"root_parts\":{},\"clusters\":{},\"hard_loose\":{},\"advisories\":{},\"ms\":{:.2},\"findings\":[{}]}}",
                json_escape(mname),
                shake_rep.total_parts,
                shake_rep.root_parts,
                shake_rep.total_clusters,
                hard.len(),
                adv.len(),
                dt_ms,
                cl_json.join(",")
            ));
        } else {
            let status_tag = if hard.is_empty() && (!strict || adv.is_empty()) {
                "PASS"
            } else {
                "FAIL"
            };
            println!("{}", "=".repeat(80));
            println!(
                "6-DOF TREE-SHAKE AUDIT: {} ({} pcs, {:.1} ms)  [{}]",
                mname, shake_rep.total_parts, dt_ms, status_tag
            );
            println!("{}", "=".repeat(80));
            println!(
                "  Rigid root cluster : {}/{} pcs | total rigid clusters = {} | declared/spinner = {} | cargo = {}",
                shake_rep.root_parts,
                shake_rep.total_parts,
                shake_rep.total_clusters,
                declared_cnt,
                cargo_cnt
            );
            println!(
                "  Shake findings     : {} LOOSE (hard) | {} SWIVEL/WEAK (advisory)",
                hard.len(),
                adv.len()
            );
            for c in &hard {
                println!(
                    "  [LOOSE]  {:16?} ({:3} pcs, rot={} trans={}) subs=[{}] via {} :: {}",
                    c.status,
                    c.parts.len(),
                    c.free_rot_dofs,
                    c.free_trans_dofs,
                    c.submodels.join(","),
                    c.joint_summary,
                    c.sample_parts.join(", ")
                );
            }
            for c in &adv {
                println!(
                    "  [SWIVEL] {:16?} ({:3} pcs, rot={} trans={}) subs=[{}] via {} :: {}",
                    c.status,
                    c.parts.len(),
                    c.free_rot_dofs,
                    c.free_trans_dofs,
                    c.submodels.join(","),
                    c.joint_summary,
                    c.sample_parts.join(", ")
                );
            }
            if verbose {
                for c in &shake_rep.clusters {
                    if matches!(
                        c.status,
                        ClusterStatus::GroundedRoot
                            | ClusterStatus::DeclaredKinematic
                            | ClusterStatus::IntentionalSpinner
                    ) {
                        println!(
                            "  [RIG_OK] {:18?} ({:3} pcs, rot={} trans={}) subs=[{}] via {} :: {}",
                            c.status,
                            c.parts.len(),
                            c.free_rot_dofs,
                            c.free_trans_dofs,
                            c.submodels.join(","),
                            c.joint_summary,
                            c.sample_parts.join(", ")
                        );
                    }
                }
            }
        }
    }

    if json_out {
        println!("[{}]", json_entries.join(","));
    } else {
        println!("{}", "=".repeat(80));
        println!(
            "TREE-SHAKE SUMMARY: {} hard loose cluster(s), {} swivel/weak advisory(ies) across {} model(s).",
            total_hard,
            total_adv,
            models.len()
        );
    }

    if total_hard > 0 || (strict && total_adv > 0) {
        ExitCode::from(1)
    } else {
        ExitCode::SUCCESS
    }
}

fn cmd_check(args: &[String]) -> ExitCode {
    let mut models: Vec<PathBuf> = Vec::new();
    let mut ldraw_dir = default_ldraw_dir();
    let mut ports_path = default_ports_path();
    let mut strict_rigidity = false;
    let mut verbose = false;

    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--ldraw-dir" if i + 1 < args.len() => {
                ldraw_dir = PathBuf::from(&args[i + 1]);
                i += 2;
            }
            "--ports" if i + 1 < args.len() => {
                ports_path = PathBuf::from(&args[i + 1]);
                i += 2;
            }
            "--strict-rigidity" => {
                strict_rigidity = true;
                i += 1;
            }
            "--verbose" | "-v" => {
                verbose = true;
                i += 1;
            }
            s if s.starts_with('-') => {
                eprintln!("Unknown option: {}", s);
                return ExitCode::from(2);
            }
            s => {
                models.push(PathBuf::from(s));
                i += 1;
            }
        }
    }

    if models.is_empty() {
        print_usage();
        return ExitCode::from(2);
    }

    let db = match PortDb::load(&ports_path, ldraw_dir) {
        Ok(d) => d,
        Err(e) => {
            eprintln!("ERROR: {}", e);
            return ExitCode::from(1);
        }
    };

    let mut total_errs = 0usize;
    let mut total_warns = 0usize;

    for mpath in &models {
        let t0 = Instant::now();
        let doc = match MpdDoc::parse_file(mpath) {
            Ok(d) => d,
            Err(e) => {
                eprintln!("ERROR: {}", e);
                return ExitCode::from(1);
            }
        };
        let parts = doc.flatten();
        let mname = mpath
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("model.mpd");
        let rep = analyze_connections(&parts, &db, mname, mname.starts_with("impl_"), strict_rigidity);
        let dt_ms = t0.elapsed().as_secs_f64() * 1000.0;
        let errs = rep.errors();
        let warns = rep.warnings();
        total_errs += errs.len();
        total_warns += warns.len();

        let status = if errs.is_empty() && warns.is_empty() {
            "PASS"
        } else {
            "FAIL"
        };
        println!("{}", "=".repeat(80));
        println!(
            "RUST CONNECTION & STRUCTURAL AUDIT: {} ({} pcs, {:.1} ms)  [{}]",
            mname, rep.part_count, dt_ms, status
        );
        println!("{}", "=".repeat(80));
        let mut jc: Vec<_> = rep.joint_counts.iter().collect();
        jc.sort_by_key(|(k, _)| *k);
        let jc_str = jc
            .iter()
            .map(|(k, v)| format!("{}={}", k, v))
            .collect::<Vec<_>>()
            .join(", ");
        println!("  Verified joints ({} total): {}", rep.edges.len(), jc_str);
        println!(
            "  Structural main body: {}/{} pcs | Findings: {} ERROR(s), {} WARN(s)",
            rep.islands.first().map(|c| c.len()).unwrap_or(0),
            rep.part_count,
            errs.len(),
            warns.len()
        );
        for f in &errs {
            println!("  [ERROR] {:22}: {}", f.code, f.message);
        }
        for f in &warns {
            println!("  [WARN]  {:22}: {}", f.code, f.message);
        }
        if verbose {
            for f in &rep.findings {
                if f.severity == Severity::Info {
                    println!("  [INFO]  {:22}: {}", f.code, f.message);
                }
            }
        }
    }

    println!("{}", "=".repeat(80));
    if total_errs == 0 && total_warns == 0 {
        println!(
            "SUMMARY: ALL {} AUDIT(S) PASSED WITH 0 ERRORS, 0 WARNINGS!",
            models.len()
        );
        ExitCode::SUCCESS
    } else {
        println!(
            "SUMMARY: {} ERROR(s), {} WARN(s) across {} audit(s).",
            total_errs,
            total_warns,
            models.len()
        );
        ExitCode::from(1)
    }
}

/// Parallel step-by-step structural tree-shaker for building instruction books!
/// Expects `--steps <json>` where JSON is an array of `{"step_id": "...", "indices": [0, 1, ...]}`.
fn cmd_shake_steps(args: &[String]) -> ExitCode {
    let mut mpd_path: Option<PathBuf> = None;
    let mut steps_path: Option<PathBuf> = None;
    let mut ldraw_dir = default_ldraw_dir();
    let mut ports_path = default_ports_path();

    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--steps" if i + 1 < args.len() => {
                steps_path = Some(PathBuf::from(&args[i + 1]));
                i += 2;
            }
            "--ldraw-dir" if i + 1 < args.len() => {
                ldraw_dir = PathBuf::from(&args[i + 1]);
                i += 2;
            }
            "--ports" if i + 1 < args.len() => {
                ports_path = PathBuf::from(&args[i + 1]);
                i += 2;
            }
            s if !s.starts_with('-') && mpd_path.is_none() => {
                mpd_path = Some(PathBuf::from(s));
                i += 1;
            }
            s => {
                eprintln!("Unknown/extra arg: {}", s);
                return ExitCode::from(2);
            }
        }
    }

    let (Some(mpd), Some(sp)) = (mpd_path, steps_path) else {
        print_usage();
        return ExitCode::from(2);
    };

    let db = match PortDb::load(&ports_path, ldraw_dir) {
        Ok(d) => d,
        Err(e) => {
            eprintln!("ERROR: {}", e);
            return ExitCode::from(1);
        }
    };
    let doc = match MpdDoc::parse_file(&mpd) {
        Ok(d) => d,
        Err(e) => {
            eprintln!("ERROR: {}", e);
            return ExitCode::from(1);
        }
    };
    let full_parts = doc.flatten();
    db.prewarm(&full_parts);

    let steps_raw = match fs::read_to_string(&sp).and_then(|s| {
        parse_json(&s).map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))
    }) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("ERROR reading steps JSON {}: {}", sp.display(), e);
            return ExitCode::from(1);
        }
    };
    let Some(arr) = steps_raw.as_arr() else {
        eprintln!("ERROR: steps JSON must be an array");
        return ExitCode::from(1);
    };

    let step_defs: Vec<(String, Vec<usize>)> = arr
        .iter()
        .filter_map(|item| {
            let sid = item.get("step_id")?.as_str()?.to_string();
            let idxs: Vec<usize> = item
                .get("indices")?
                .as_arr()?
                .iter()
                .filter_map(|v| v.as_f64().map(|x| x as usize))
                .collect();
            Some((sid, idxs))
        })
        .collect();

    let t0 = Instant::now();
    let n_threads = thread::available_parallelism()
        .map(|n| n.get())
        .unwrap_or(4)
        .min(step_defs.len().max(1));
    let chunk_size = (step_defs.len() + n_threads - 1) / n_threads;

    let results: Vec<(String, usize, usize, Vec<String>)> = thread::scope(|scope| {
        let mut handles = Vec::new();
        for chunk in step_defs.chunks(chunk_size.max(1)) {
            let db_ref = &db;
            let full_ref = &full_parts;
            handles.push(scope.spawn(move || {
                let mut local = Vec::new();
                for (sid, idxs) in chunk {
                    let sub_parts: Vec<PlacedPart> = idxs
                        .iter()
                        .enumerate()
                        .filter_map(|(new_i, &old_i)| {
                            full_ref.get(old_i).map(|p| {
                                let mut c = p.clone();
                                c.idx = new_i;
                                c
                            })
                        })
                        .collect();
                    let audit = analyze_connections(&sub_parts, db_ref, sid, true, false);
                    let rep = run_tree_shake(&sub_parts, &audit, db_ref, None);
                    let disc: Vec<String> = rep
                        .clusters
                        .iter()
                        .filter(|c| c.status == ClusterStatus::Disconnected)
                        .map(|c| {
                            format!(
                                "DISCONNECTED({} pcs: {})",
                                c.parts.len(),
                                c.sample_parts.join(", ")
                            )
                        })
                        .collect();
                    let loose_slide = rep
                        .clusters
                        .iter()
                        .filter(|c| c.status == ClusterStatus::LooseSlide)
                        .count();
                    local.push((sid.clone(), disc.len(), loose_slide, disc));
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

    let mut total_disc = 0usize;
    let mut total_slide = 0usize;
    for (sid, dcnt, scnt, msgs) in &results {
        total_disc += *dcnt;
        total_slide += *scnt;
        for m in msgs {
            println!("  [ERROR] {}: {}", sid, m);
        }
    }
    println!(
        "STEP TREE-SHAKE ({} steps in {:.1} ms): {} disconnected step island(s), {} intermediate unretained slide(s)",
        results.len(),
        t0.elapsed().as_secs_f64() * 1000.0,
        total_disc,
        total_slide
    );
    if total_disc > 0 {
        ExitCode::from(1)
    } else {
        ExitCode::SUCCESS
    }
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        print_usage();
        return ExitCode::from(2);
    }
    match args[1].as_str() {
        "shake" => cmd_shake(&args[2..]),
        "check" => cmd_check(&args[2..]),
        "shake-steps" => cmd_shake_steps(&args[2..]),
        "-h" | "--help" => {
            print_usage();
            ExitCode::SUCCESS
        }
        other => {
            eprintln!("Unknown subcommand: {}", other);
            print_usage();
            ExitCode::from(2)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::math::{Mat3, Vec3};
    use std::path::Path;

    fn test_db() -> PortDb {
        let root = Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .unwrap()
            .parent()
            .unwrap();
        let ports = root.join("data/ldraw_ports.json");
        PortDb::load(&ports, default_ldraw_dir()).expect("load ldraw_ports.json")
    }

    #[test]
    fn test_gear_teeth_alone_are_structurally_disconnected() {
        let db = test_db();
        let rot_gear = Mat3::IDENTITY;
        let rot_axle_z = Mat3([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]]);
        let parts = vec![
            PlacedPart { idx: 0, submodel: "base".into(), part: "3705".into(), color: 0, pos: Vec3::new(0.0, 0.0, 0.0), rot: rot_axle_z, comment: "axle A".into() },
            PlacedPart { idx: 1, submodel: "base".into(), part: "94925".into(), color: 72, pos: Vec3::new(0.0, 0.0, 0.0), rot: rot_gear, comment: "gear A".into() },
            PlacedPart { idx: 2, submodel: "base".into(), part: "3713".into(), color: 71, pos: Vec3::new(0.0, 0.0, 20.0), rot: rot_gear, comment: "bush A".into() },
            PlacedPart { idx: 3, submodel: "floating".into(), part: "3705".into(), color: 0, pos: Vec3::new(40.0, 0.0, 0.0), rot: rot_axle_z, comment: "axle B".into() },
            PlacedPart { idx: 4, submodel: "floating".into(), part: "94925".into(), color: 72, pos: Vec3::new(40.0, 0.0, 0.0), rot: rot_gear, comment: "gear B".into() },
        ];
        let audit = analyze_connections(&parts, &db, "gear_only", false, false);
        assert!(audit.edges.iter().any(|e| e.kind == "GEAR_MESH" && !e.structural));
        assert!(audit.errors().iter().any(|f| f.code == "DISCONNECTED_ISLAND"));
        let shake = run_tree_shake(&parts, &audit, &db, None);
        assert!(shake.clusters.iter().any(|c| c.status == ClusterStatus::Disconnected));
    }

    #[test]
    fn test_single_pin_vs_two_pin_rigid_weld() {
        let db = test_db();
        let rot_beam_x = Mat3([[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]);
        let p_loose = vec![
            PlacedPart { idx: 0, submodel: "frame".into(), part: "32316".into(), color: 71, pos: Vec3::new(0.0, 0.0, 0.0), rot: rot_beam_x, comment: "beam A".into() },
            PlacedPart { idx: 1, submodel: "frame".into(), part: "3673".into(), color: 71, pos: Vec3::new(10.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "pin 1".into() },
            PlacedPart { idx: 2, submodel: "frame".into(), part: "32316".into(), color: 71, pos: Vec3::new(20.0, 0.0, 0.0), rot: rot_beam_x, comment: "beam B".into() },
        ];
        let a_loose = analyze_connections(&p_loose, &db, "one_pin", false, false);
        let s_loose = run_tree_shake(&p_loose, &a_loose, &db, None);
        assert_eq!(s_loose.hard_loose().len(), 1);
        assert_eq!(s_loose.hard_loose()[0].status, ClusterStatus::LooseFreeSpin);

        let mut p_rigid = p_loose;
        p_rigid.push(PlacedPart { idx: 3, submodel: "frame".into(), part: "3673".into(), color: 71, pos: Vec3::new(10.0, 0.0, 20.0), rot: Mat3::IDENTITY, comment: "pin 2".into() });
        let a_rigid = analyze_connections(&p_rigid, &db, "two_pins", false, false);
        let s_rigid = run_tree_shake(&p_rigid, &a_rigid, &db, None);
        assert_eq!(s_rigid.total_clusters, 1);
        assert!(s_rigid.hard_loose().is_empty());
    }

    #[test]
    fn test_unretained_axle_slide_vs_bilaterally_retained_axle() {
        let db = test_db();
        let rot_beam_x = Mat3([[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]);
        let rot_gear_x = Mat3([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]]);
        let p_slip = vec![
            PlacedPart { idx: 0, submodel: "frame".into(), part: "32316".into(), color: 71, pos: Vec3::new(0.0, 0.0, 0.0), rot: rot_beam_x, comment: "bearing beam".into() },
            PlacedPart { idx: 1, submodel: "rotor".into(), part: "3705".into(), color: 0, pos: Vec3::new(0.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "4L shaft".into() },
            PlacedPart { idx: 2, submodel: "rotor".into(), part: "94925".into(), color: 72, pos: Vec3::new(20.0, 0.0, 0.0), rot: rot_gear_x, comment: "16T gear".into() },
        ];
        let a_slip = analyze_connections(&p_slip, &db, "slip_axle", false, false);
        let s_slip = run_tree_shake(&p_slip, &a_slip, &db, None);
        assert!(s_slip.hard_loose().iter().any(|c| c.status == ClusterStatus::LooseSlide));

        let mut p_ret = p_slip;
        p_ret.push(PlacedPart { idx: 3, submodel: "rotor".into(), part: "3713".into(), color: 71, pos: Vec3::new(-20.0, 0.0, 0.0), rot: rot_gear_x, comment: "retainer bush".into() });
        let a_ret = analyze_connections(&p_ret, &db, "ret_axle", false, false);
        let s_ret = run_tree_shake(&p_ret, &a_ret, &db, None);
        assert!(s_ret.hard_loose().is_empty(), "Expected 0 hard loose, got {:?}", s_ret.hard_loose());
    }

    #[test]
    fn test_single_stud_swivel_vs_two_stud_weld() {
        let db = test_db();
        let p_swivel = vec![
            PlacedPart { idx: 0, submodel: "body".into(), part: "3020".into(), color: 2, pos: Vec3::new(0.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "base 2x4".into() },
            PlacedPart { idx: 1, submodel: "body".into(), part: "3623".into(), color: 4, pos: Vec3::new(50.0, -8.0, 10.0), rot: Mat3::IDENTITY, comment: "1-stud cantilevered 1x3".into() },
        ];
        let a_sw = analyze_connections(&p_swivel, &db, "stud_swivel", false, false);
        let s_sw = run_tree_shake(&p_swivel, &a_sw, &db, None);
        assert_eq!(s_sw.advisories().len(), 1);
        assert_eq!(s_sw.advisories()[0].status, ClusterStatus::SwivelRisk);

        let p_locked = vec![
            PlacedPart { idx: 0, submodel: "body".into(), part: "3020".into(), color: 2, pos: Vec3::new(0.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "base 2x4".into() },
            PlacedPart { idx: 1, submodel: "body".into(), part: "3623".into(), color: 4, pos: Vec3::new(30.0, -8.0, 10.0), rot: Mat3::IDENTITY, comment: "2-stud locked 1x3".into() },
        ];
        let a_lk = analyze_connections(&p_locked, &db, "stud_locked", false, false);
        let s_lk = run_tree_shake(&p_locked, &a_lk, &db, None);
        assert_eq!(s_lk.total_clusters, 1);
        assert!(s_lk.advisories().is_empty());
    }

    #[test]
    fn test_planar_4bar_stays_mobile_while_two_axle_bridge_contracts_globally() {
        let db = test_db();
        // 1. Planar 4-bar parallelogram ring of 4 1x2 plates (each corner is 1 vertical stud = revolute Y):
        //    This is geometrically a 1-DOF parallelogram mechanism -> MUST NOT be falsely welded!
        let rot_z_dir = Mat3([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]]);
        let four_bar = vec![
            PlacedPart { idx: 0, submodel: "link".into(), part: "3023".into(), color: 2, pos: Vec3::new(-10.0, 0.0, 0.0), rot: rot_z_dir, comment: "left 1x2".into() },
            PlacedPart { idx: 1, submodel: "link".into(), part: "3023".into(), color: 2, pos: Vec3::new(10.0, 0.0, 0.0), rot: rot_z_dir, comment: "right 1x2".into() },
            PlacedPart { idx: 2, submodel: "link".into(), part: "3023".into(), color: 4, pos: Vec3::new(0.0, -8.0, -10.0), rot: Mat3::IDENTITY, comment: "front 1x2".into() },
            PlacedPart { idx: 3, submodel: "link".into(), part: "3023".into(), color: 4, pos: Vec3::new(0.0, -8.0, 10.0), rot: Mat3::IDENTITY, comment: "back 1x2".into() },
        ];
        let a_fb = analyze_connections(&four_bar, &db, "four_bar", false, false);
        let s_fb = run_tree_shake(&four_bar, &a_fb, &db, None);
        assert!(s_fb.total_clusters > 1, "Planar 4-bar parallelogram is 1-DOF and must not collapse to 1 rigid body!");

        // 2. Two parallel 1x5 beams (32316) bridged ONLY by two retained spinning 4L cross-axles (3705):
        //    ZERO direct beam-beam edges and ZERO rigid triangles (axles spin freely inside round holes),
        //    yet BOTH beams are 100% mutually rigid via Global Block-Jacobi PCGLS contraction!
        let rot_beam_x = Mat3([[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]);
        let rot_bush_x = Mat3([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]]);
        let bridged = vec![
            PlacedPart { idx: 0, submodel: "frame".into(), part: "32316".into(), color: 2, pos: Vec3::new(0.0, 0.0, 0.0), rot: rot_beam_x, comment: "left beam 5L".into() },
            PlacedPart { idx: 1, submodel: "frame".into(), part: "32316".into(), color: 2, pos: Vec3::new(20.0, 0.0, 0.0), rot: rot_beam_x, comment: "right beam 5L".into() },
            // Axle 1 at Z = 0 along X (-30..+50) with retaining bushes at X = -20 and X = +40
            PlacedPart { idx: 2, submodel: "frame".into(), part: "3705".into(), color: 0, pos: Vec3::new(10.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "front tie axle 4L".into() },
            PlacedPart { idx: 3, submodel: "frame".into(), part: "3713".into(), color: 71, pos: Vec3::new(-20.0, 0.0, 0.0), rot: rot_bush_x, comment: "bush F left".into() },
            PlacedPart { idx: 4, submodel: "frame".into(), part: "3713".into(), color: 71, pos: Vec3::new(40.0, 0.0, 0.0), rot: rot_bush_x, comment: "bush F right".into() },
            // Axle 2 at Z = 40 along X (-30..+50) with retaining bushes at X = -20 and X = +40
            PlacedPart { idx: 5, submodel: "frame".into(), part: "3705".into(), color: 0, pos: Vec3::new(10.0, 0.0, 40.0), rot: Mat3::IDENTITY, comment: "rear tie axle 4L".into() },
            PlacedPart { idx: 6, submodel: "frame".into(), part: "3713".into(), color: 71, pos: Vec3::new(-20.0, 0.0, 40.0), rot: rot_bush_x, comment: "bush R left".into() },
            PlacedPart { idx: 7, submodel: "frame".into(), part: "3713".into(), color: 71, pos: Vec3::new(40.0, 0.0, 40.0), rot: rot_bush_x, comment: "bush R right".into() },
        ];
        let a_br = analyze_connections(&bridged, &db, "two_axle_bridge", false, false);
        let s_br = run_tree_shake(&bridged, &a_br, &db, None);
        // The two beams (0 and 1) MUST contract into the SAME grounded cluster,
        // and the two spinning cross-axle shafts are clean IntentionalSpinners (0 hard loose, 0 advisories)!
        let root_has_both_beams = s_br
            .clusters
            .iter()
            .any(|c| c.parts.contains(&0) && c.parts.contains(&1));
        assert!(root_has_both_beams, "Global PCGLS must lock both beams bridged by 2 spinning cross-axles! clusters={:?}", s_br.clusters);
        assert!(s_br.hard_loose().is_empty(), "Expected 0 hard loose, got {:?}", s_br.hard_loose());
        assert!(s_br.advisories().is_empty(), "Expected 0 advisories, got {:?}", s_br.advisories());
    }
}
