mod joints;
mod json;
mod ldraw;
mod math;
mod mesh;
mod rig;
mod shake;
mod stability;

use std::collections::HashSet;
use std::env;
use std::fs;
use std::path::PathBuf;
use std::process::ExitCode;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::thread;
use std::time::Instant;

use joints::{analyze_connections, Severity};
use json::{json_escape, parse_json};
use ldraw::{MpdDoc, PlacedPart, PortDb};
use mesh::{collide_parts, run_inspector_scene, MeshDb};
use rig::{build_dof_sweep_poses, RigDef, RigScene};
use shake::{extract_declared_mobile_submodels, run_tree_shake, ClusterStatus};
use stability::run_stability_audit;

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

fn default_parts_dir() -> PathBuf {
    let local = PathBuf::from("docs/viewer/parts");
    if local.exists() {
        return local;
    }
    if let Ok(exe) = env::current_exe() {
        for anc in exe.ancestors() {
            let cand = anc.join("docs/viewer/parts");
            if cand.exists() {
                return cand;
            }
        }
    }
    local
}

fn print_usage() {
    eprintln!(
        "lego-check — Fast Rust 6-DOF LEGO structural tree-shaker, force-weighted stability auditor, DOF sweeper & 3D collider\n\n\
         Usage:\n  \
           lego-check shake <model.mpd>... [--rig <rig.json>] [--ldraw-dir <dir>] [--ports <json>] [--strict] [--verbose] [--json]\n  \
           lego-check stability <model.mpd>... [--rig <rig.json>] [--ldraw-dir <dir>] [--ports <json>] [--strict] [--verbose] [--json]\n  \
           lego-check check <model.mpd>... [--collide] [--parts-dir <dir>] [--inset <ldu>] [--ldraw-dir <dir>] [--ports <json>] [--strict-rigidity] [--verbose]\n  \
           lego-check sweep <model.mpd> --rig <rig.json> [--collide] [--shake] [--dof <id>]... [--parts-dir <dir>] [--inset <ldu>] [--ldraw-dir <dir>] [--ports <json>] [--strict-rigidity]\n  \
           lego-check shake-steps <model.mpd> --steps <steps.json> [--ldraw-dir <dir>] [--ports <json>]\n  \
           lego-check inspect <parts_dir> <scene.txt> [--inset <ldu>]\n"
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
    let mut parts_dir = default_parts_dir();
    let mut do_collide = false;
    let mut inset: f32 = 1.4;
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
            "--parts-dir" if i + 1 < args.len() => {
                parts_dir = PathBuf::from(&args[i + 1]);
                i += 2;
            }
            "--inset" if i + 1 < args.len() => {
                inset = args[i + 1].parse().unwrap_or(1.4);
                i += 2;
            }
            "--collide" => {
                do_collide = true;
                i += 1;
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

    // Parse all models up front so we can load all LMSH .bin meshes once if --collide is set
    let mut loaded: Vec<(String, Vec<PlacedPart>)> = Vec::with_capacity(models.len());
    for mpath in &models {
        let doc = match MpdDoc::parse_file(mpath) {
            Ok(d) => d,
            Err(e) => {
                eprintln!("ERROR: {}", e);
                return ExitCode::from(1);
            }
        };
        let mname = mpath
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("model.mpd")
            .to_string();
        loaded.push((mname, doc.flatten()));
    }

    let mesh_db = if do_collide {
        let all_pids = loaded
            .iter()
            .flat_map(|(_, ps)| ps.iter().map(|p| p.part.clone()));
        Some(MeshDb::load_for_parts(&parts_dir, all_pids))
    } else {
        None
    };

    let mut total_errs = 0usize;
    let mut total_warns = 0usize;
    let mut total_clashes = 0usize;

    for (mname, parts) in &loaded {
        let t0 = Instant::now();
        let rep = analyze_connections(parts, &db, mname, mname.starts_with("impl_"), strict_rigidity);
        let clashes = match &mesh_db {
            Some(mdb) => collide_parts(parts, mdb, &rep.verified_pairs, inset, 8),
            None => Vec::new(),
        };
        let dt_ms = t0.elapsed().as_secs_f64() * 1000.0;
        let errs = rep.errors();
        let warns = rep.warnings();
        total_errs += errs.len();
        total_warns += warns.len();
        total_clashes += clashes.len();

        let status = if errs.is_empty() && warns.is_empty() && clashes.is_empty() {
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
        if do_collide {
            println!(
                "  Structural main body: {}/{} pcs | Findings: {} ERROR(s), {} WARN(s) | 3D clashes: {}",
                rep.islands.first().map(|c| c.len()).unwrap_or(0),
                rep.part_count,
                errs.len(),
                warns.len(),
                clashes.len()
            );
        } else {
            println!(
                "  Structural main body: {}/{} pcs | Findings: {} ERROR(s), {} WARN(s)",
                rep.islands.first().map(|c| c.len()).unwrap_or(0),
                rep.part_count,
                errs.len(),
                warns.len()
            );
        }
        for f in &errs {
            println!("  [ERROR] {:22}: {}", f.code, f.message);
        }
        for f in &warns {
            println!("  [WARN]  {:22}: {}", f.code, f.message);
        }
        for c in &clashes {
            println!(
                "  [CLASH] {} <-> {} (tris={} @ {:.1},{:.1},{:.1})",
                c.a_desc, c.b_desc, c.tris, c.pt.x, c.pt.y, c.pt.z
            );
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
    if total_errs == 0 && total_warns == 0 && total_clashes == 0 {
        println!(
            "SUMMARY: ALL {} AUDIT(S) PASSED WITH 0 ERRORS, 0 WARNINGS, 0 COLLISIONS!",
            models.len()
        );
        ExitCode::SUCCESS
    } else {
        println!(
            "SUMMARY: {} ERROR(s), {} WARN(s), {} COLLISION(s) across {} audit(s).",
            total_errs,
            total_warns,
            total_clashes,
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

/// Parallel kinematic multi-pose DOF sweep + exact 3D LMSH mesh collision verifier!
fn cmd_sweep(args: &[String]) -> ExitCode {
    let mut mpd_path: Option<PathBuf> = None;
    let mut rig_path: Option<PathBuf> = None;
    let mut ldraw_dir = default_ldraw_dir();
    let mut ports_path = default_ports_path();
    let mut parts_dir = default_parts_dir();
    let mut do_collide = false;
    let mut do_shake = false;
    let mut strict_rigidity = false;
    let mut inset: f32 = 1.4;
    let mut only_dofs: Vec<String> = Vec::new();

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
            "--parts-dir" if i + 1 < args.len() => {
                parts_dir = PathBuf::from(&args[i + 1]);
                i += 2;
            }
            "--inset" if i + 1 < args.len() => {
                inset = args[i + 1].parse().unwrap_or(1.4);
                i += 2;
            }
            "--dof" if i + 1 < args.len() => {
                only_dofs.push(args[i + 1].clone());
                i += 2;
            }
            "--collide" => {
                do_collide = true;
                i += 1;
            }
            "--shake" => {
                do_shake = true;
                i += 1;
            }
            "--strict-rigidity" => {
                strict_rigidity = true;
                i += 1;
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

    let (Some(mpd), Some(rp)) = (mpd_path, rig_path) else {
        print_usage();
        return ExitCode::from(2);
    };

    let t_total = Instant::now();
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
    let rig_json = match fs::read_to_string(&rp).and_then(|s| {
        parse_json(&s).map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))
    }) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("ERROR reading rig {}: {}", rp.display(), e);
            return ExitCode::from(1);
        }
    };
    let rig_def = match RigDef::from_json(&rig_json) {
        Ok(r) => r,
        Err(e) => {
            eprintln!("ERROR parsing rig {}: {}", rp.display(), e);
            return ExitCode::from(1);
        }
    };
    let declared_mobile = extract_declared_mobile_submodels(&rig_json);

    let mut scene = RigScene::from_mpd(&doc);
    scene.apply_reparenting(&rig_def);

    // Prewarm LDraw .dat port cache and LMSH .bin mesh cache ONCE before parallel pose sweep!
    let rest_parts = scene.eval_pose(&rig_def, &std::collections::HashMap::new());
    db.prewarm(&rest_parts);
    let mesh_db = if do_collide {
        Some(MeshDb::load_for_parts(
            &parts_dir,
            rest_parts.iter().map(|p| p.part.clone()),
        ))
    } else {
        None
    };

    let only_slice = if only_dofs.is_empty() {
        None
    } else {
        Some(only_dofs.as_slice())
    };
    let poses = build_dof_sweep_poses(&rig_def, only_slice);
    let n_poses = poses.len();
    let mname = mpd
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("model.mpd");
    let rname = rp
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("rig.json");

    struct PoseOutcome {
        idx: usize,
        label: String,
        joints: usize,
        err_lines: Vec<String>,
        warn_lines: Vec<String>,
        clash_lines: Vec<String>,
        shake_loose: usize,
        shake_lines: Vec<String>,
    }

    let next_idx = AtomicUsize::new(0);
    let n_threads = thread::available_parallelism()
        .map(|n| n.get())
        .unwrap_or(4)
        .min(n_poses.max(1));

    let mut outcomes: Vec<PoseOutcome> = thread::scope(|scope| {
        let mut handles = Vec::with_capacity(n_threads);
        for _ in 0..n_threads {
            let db_ref = &db;
            let scene_ref = &scene;
            let rig_ref = &rig_def;
            let poses_ref = &poses;
            let mesh_ref = &mesh_db;
            let dm_ref = &declared_mobile;
            let ctr = &next_idx;
            handles.push(scope.spawn(move || {
                let mut local = Vec::new();
                loop {
                    let pi = ctr.fetch_add(1, Ordering::Relaxed);
                    if pi >= poses_ref.len() {
                        break;
                    }
                    let (label, overrides) = &poses_ref[pi];
                    let posed = scene_ref.eval_pose(rig_ref, overrides);
                    let rep = analyze_connections(
                        &posed,
                        db_ref,
                        &format!("{}[{}]", mname, label),
                        false,
                        strict_rigidity,
                    );
                    let clashes = match mesh_ref {
                        Some(mdb) => collide_parts(&posed, mdb, &rep.verified_pairs, inset, 8),
                        None => Vec::new(),
                    };
                    let (shake_loose, shake_lines) = if do_shake {
                        let sr = run_tree_shake(&posed, &rep, db_ref, Some(dm_ref));
                        let hard = sr.hard_loose();
                        let lines = hard
                            .iter()
                            .map(|c| {
                                format!(
                                    "         [LOOSE] {:16?} ({} pcs) subs=[{}] via {} :: {}",
                                    c.status,
                                    c.parts.len(),
                                    c.submodels.join(","),
                                    c.joint_summary,
                                    c.sample_parts.join(", ")
                                )
                            })
                            .collect();
                        (hard.len(), lines)
                    } else {
                        (0, Vec::new())
                    };
                    let err_lines = rep
                        .errors()
                        .iter()
                        .map(|f| format!("         [ERROR] {:20}: {}", f.code, f.message))
                        .collect();
                    let warn_lines = rep
                        .warnings()
                        .iter()
                        .map(|f| format!("         [WARN]  {:20}: {}", f.code, f.message))
                        .collect();
                    let clash_lines = clashes
                        .iter()
                        .map(|c| {
                            format!(
                                "         [CLASH] {} <-> {} (tris={} @ {:.1},{:.1},{:.1})",
                                c.a_desc, c.b_desc, c.tris, c.pt.x, c.pt.y, c.pt.z
                            )
                        })
                        .collect();
                    local.push(PoseOutcome {
                        idx: pi,
                        label: label.clone(),
                        joints: rep.edges.len(),
                        err_lines,
                        warn_lines,
                        clash_lines,
                        shake_loose,
                        shake_lines,
                    });
                }
                local
            }));
        }
        let mut all = Vec::with_capacity(n_poses);
        for h in handles {
            all.extend(h.join().unwrap());
        }
        all
    });
    outcomes.sort_by_key(|o| o.idx);

    let dt_s = t_total.elapsed().as_secs_f64();
    println!("{}", "=".repeat(80));
    println!(
        "RUST KINEMATIC DOF SWEEP: {} + {} ({} poses, {:.2}s)",
        mname, rname, n_poses, dt_s
    );
    println!("{}", "=".repeat(80));

    let mut total_errs = 0usize;
    let mut total_warns = 0usize;
    let mut total_clashes = 0usize;
    let mut total_loose = 0usize;

    for o in &outcomes {
        total_errs += o.err_lines.len();
        total_warns += o.warn_lines.len();
        total_clashes += o.clash_lines.len();
        total_loose += o.shake_loose;
        let ok = o.err_lines.is_empty()
            && o.warn_lines.is_empty()
            && o.clash_lines.is_empty()
            && (!do_shake || o.shake_loose == 0);
        let status = if ok { "PASS" } else { "FAIL" };
        let col_str = if do_collide {
            format!(" | clashes={}", o.clash_lines.len())
        } else {
            String::new()
        };
        let shake_str = if do_shake {
            format!(" | loose={}", o.shake_loose)
        } else {
            String::new()
        };
        println!(
            "  [{}] {:22}: {} ERR, {} WARN, joints={}{}{}",
            status,
            o.label,
            o.err_lines.len(),
            o.warn_lines.len(),
            o.joints,
            col_str,
            shake_str
        );
        for l in &o.err_lines {
            println!("{}", l);
        }
        for l in &o.warn_lines {
            println!("{}", l);
        }
        for l in &o.clash_lines {
            println!("{}", l);
        }
        for l in &o.shake_lines {
            println!("{}", l);
        }
    }

    println!("{}", "=".repeat(80));
    if total_errs == 0 && total_warns == 0 && total_clashes == 0 && (!do_shake || total_loose == 0)
    {
        println!(
            "SUMMARY: ALL {} POSES PASSED WITH 0 ERRORS, 0 WARNINGS, 0 COLLISIONS ({:.2}s)!",
            n_poses, dt_s
        );
        ExitCode::SUCCESS
    } else {
        println!(
            "SUMMARY: {} ERROR(s), {} WARN(s), {} COLLISION(s), {} LOOSE across {} poses.",
            total_errs, total_warns, total_clashes, total_loose, n_poses
        );
        ExitCode::from(1)
    }
}

/// Drop-in CLI replacement for `tools/lego_inspector`:
/// `lego-check inspect <parts_dir> <scene.txt> [--inset LDU]`
fn cmd_inspect(args: &[String]) -> ExitCode {
    if args.len() < 2 {
        eprintln!("Usage: lego-check inspect <parts_dir> <scene.txt> [--inset LDU]");
        return ExitCode::from(2);
    }
    let parts_dir = PathBuf::from(&args[0]);
    let scene_path = PathBuf::from(&args[1]);
    let mut inset: f32 = 1.25;
    let mut i = 2;
    while i < args.len() {
        if args[i] == "--inset" && i + 1 < args.len() {
            inset = args[i + 1].parse().unwrap_or(1.25);
            i += 2;
        } else {
            i += 1;
        }
    }
    match run_inspector_scene(&parts_dir, &scene_path, inset) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("ERROR: {}", e);
            ExitCode::from(1)
        }
    }
}

/// Force- & torque-weighted structural stability, pin-slop & axial-play audit:
/// `lego-check stability <model.mpd>... [--rig <rig.json>] [--strict] [--verbose] [--json]`
fn cmd_stability(args: &[String]) -> ExitCode {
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

    let mut total_errs = 0usize;
    let mut total_warns = 0usize;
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
        let audit = analyze_connections(&parts, &db, mname, is_impl, false);
        let stab = run_stability_audit(&parts, &audit, &db, declared_mobile.as_ref());
        let dt_ms = t0.elapsed().as_secs_f64() * 1000.0;

        let errs = stab.errors();
        let warns = stab.warnings();
        total_errs += errs.len();
        total_warns += warns.len();

        if json_out {
            let f_json: Vec<String> = stab
                .findings
                .iter()
                .map(|f| {
                    format!(
                        "{{\"severity\":{},\"code\":{},\"sf\":{},\"message\":{}}}",
                        json_escape(f.severity.as_str()),
                        json_escape(f.code),
                        f.safety_factor
                            .map(|v| format!("{:.3}", v))
                            .unwrap_or_else(|| "null".to_string()),
                        json_escape(&f.message)
                    )
                })
                .collect();
            json_entries.push(format!(
                "{{\"model\":{},\"parts\":{},\"mass_g\":{:.1},\"errors\":{},\"warnings\":{},\"ms\":{:.2},\"findings\":[{}]}}",
                json_escape(mname),
                stab.part_count,
                stab.total_mass_g,
                errs.len(),
                warns.len(),
                dt_ms,
                f_json.join(",")
            ));
        } else {
            let ok = errs.is_empty() && (!strict || warns.is_empty());
            println!("{}", "=".repeat(80));
            println!(
                "STRUCTURAL STABILITY & SLOP AUDIT: {} ({} pcs, ~{:.0}g, {:.1} ms)  [{}]",
                mname,
                stab.part_count,
                stab.total_mass_g,
                dt_ms,
                if ok { "PASS" } else { "FAIL" }
            );
            println!("{}", "=".repeat(80));
            println!(
                "  Findings: {} ERROR(s) | {} WARN(s)",
                errs.len(),
                warns.len()
            );
            for f in &stab.findings {
                if f.severity == Severity::Info && !verbose {
                    continue;
                }
                println!("  [{:<5}] {}: {}", f.severity.as_str(), f.code, f.message);
            }
        }
    }

    if json_out {
        println!("[{}]", json_entries.join(","));
    } else {
        println!("{}", "=".repeat(80));
        println!(
            "STABILITY SUMMARY: {} ERROR(s), {} WARN(s) across {} model(s).",
            total_errs,
            total_warns,
            models.len()
        );
    }

    if total_errs > 0 || (strict && total_warns > 0) {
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
        "stability" => cmd_stability(&args[2..]),
        "check" => cmd_check(&args[2..]),
        "sweep" => cmd_sweep(&args[2..]),
        "shake-steps" => cmd_shake_steps(&args[2..]),
        "inspect" => cmd_inspect(&args[2..]),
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

    #[test]
    fn test_lmsh_mesh_collision_detects_overlap_and_clears_valid_stack() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .unwrap()
            .parent()
            .unwrap();
        let parts_dir = root.join("docs/viewer/parts");
        let mdb = MeshDb::load_for_parts(&parts_dir, vec!["3020".to_string()]);
        assert!(mdb.meshes.contains_key("3020"), "Expected 3020.bin LMSH mesh");

        // 1. Two 2x4 plates cleanly side-by-side (X=0 and X=80) -> 0 clashes even with empty verified_pairs!
        let beside = vec![
            PlacedPart { idx: 0, submodel: "s".into(), part: "3020".into(), color: 2, pos: Vec3::new(0.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "left".into() },
            PlacedPart { idx: 1, submodel: "s".into(), part: "3020".into(), color: 4, pos: Vec3::new(80.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "right".into() },
        ];
        assert!(collide_parts(&beside, &mdb, &HashSet::new(), 1.4, 8).is_empty());

        // 2. Two 2x4 plates cleanly stacked on studs (Y=0 and Y=-8) -> verified legal STUD joint -> 0 clashes!
        let db = test_db();
        let clean = vec![
            PlacedPart { idx: 0, submodel: "s".into(), part: "3020".into(), color: 2, pos: Vec3::new(0.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "bot".into() },
            PlacedPart { idx: 1, submodel: "s".into(), part: "3020".into(), color: 4, pos: Vec3::new(0.0, -8.0, 0.0), rot: Mat3::IDENTITY, comment: "top".into() },
        ];
        let a_clean = analyze_connections(&clean, &db, "clean_stack", false, false);
        let hits_clean = collide_parts(&clean, &mdb, &a_clean.verified_pairs, 1.4, 8);
        assert!(hits_clean.is_empty(), "Valid stack should have 0 clashes, got {:?}", hits_clean);

        // 3. Two 2x4 plates interpenetrating off-grid -> NOT verified -> MUST clash!
        let overlap = vec![
            PlacedPart { idx: 0, submodel: "s".into(), part: "3020".into(), color: 2, pos: Vec3::new(0.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "a".into() },
            PlacedPart { idx: 1, submodel: "s".into(), part: "3020".into(), color: 4, pos: Vec3::new(10.0, -2.0, 5.0), rot: Mat3::IDENTITY, comment: "b".into() },
        ];
        let a_ov = analyze_connections(&overlap, &db, "overlap", false, false);
        let hits_ov = collide_parts(&overlap, &mdb, &a_ov.verified_pairs, 1.4, 8);
        assert!(!hits_ov.is_empty(), "Interpenetrating plates MUST trigger a 3D mesh clash!");
    }

    #[test]
    fn test_rig_scene_evaluates_kinematic_poses_cleanly() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .unwrap()
            .parent()
            .unwrap();
        let mpd = root.join("fendt_dieselross/models/fendt_dieselross.mpd");
        let rig_p = root.join("docs/fendt_dieselross/data/rig_tractor.json");
        let doc = MpdDoc::parse_file(&mpd).expect("parse tractor mpd");
        let rj = parse_json(&fs::read_to_string(&rig_p).expect("read rig")).expect("parse rig json");
        let rdef = RigDef::from_json(&rj).expect("RigDef");
        let mut scene = RigScene::from_mpd(&doc);
        scene.apply_reparenting(&rdef);

        let poses = build_dof_sweep_poses(&rdef, None);
        assert!(poses.len() >= 25, "Expected >= 25 tractor poses, got {}", poses.len());
        let db = test_db();
        let mdb = MeshDb::load_for_parts(
            &root.join("docs/viewer/parts"),
            scene
                .eval_pose(&rdef, &std::collections::HashMap::new())
                .into_iter()
                .map(|p| p.part),
        );
        // Check extreme combined stress pose (steer + drive + hood + hitch + mower fold!)
        let (_, combo) = poses.iter().find(|(lbl, _)| lbl == "combo_all_max").expect("combo_all_max");
        let posed = scene.eval_pose(&rdef, combo);
        let audit = analyze_connections(&posed, &db, "tractor[combo_all_max]", false, false);
        assert!(audit.errors().is_empty(), "Unexpected errors: {:?}", audit.errors());
        assert!(audit.warnings().is_empty(), "Unexpected warns: {:?}", audit.warnings());
        let clashes = collide_parts(&posed, &mdb, &audit.verified_pairs, 1.4, 8);
        assert!(clashes.is_empty(), "Unexpected clashes on combo_all_max: {:?}", clashes);
    }

    #[test]
    fn test_towball_socket_orientation_rejects_inverted_and_sideways() {
        let db = test_db();
        // Towball at (0,0,0) with stem exiting +Y (rot_z(+90): local +X -> (0,1,0), ball at (0,-12,0))
        let rot_stem_py = Mat3([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]);
        let tb = PlacedPart {
            idx: 0, submodel: "s".into(), part: "2736".into(), color: 71,
            pos: Vec3::new(0.0, 0.0, 0.0), rot: rot_stem_py, comment: "ball".into(),
        };
        // 1. Valid: 31794 IDENTITY has open mouth +Y and ball center at (0,0,-80) -> place at (0,-12,+80)
        let arm_ok = PlacedPart {
            idx: 1, submodel: "s".into(), part: "31794".into(), color: 71,
            pos: Vec3::new(0.0, -12.0, 80.0), rot: Mat3::IDENTITY, comment: "ok".into(),
        };
        let a_ok = analyze_connections(&[tb.clone(), arm_ok], &db, "tb_ok", true, false);
        assert!(a_ok.findings.iter().all(|f| f.code != "TOWBALL_SOCKET_ORIENTATION"), "Valid open-mouth towball failed: {:?}", a_ok.findings);
        assert!(a_ok.verified_pairs.contains(&(0, 1)), "Valid open-mouth towball must produce verified edge");

        // 2. Inverted 180° (rot_z(180): open mouth faces -Y, solid cap faces +Y!) -> MUST ERROR!
        let rot_inv = Mat3([[-1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]]);
        let arm_inv = PlacedPart {
            idx: 1, submodel: "s".into(), part: "31794".into(), color: 71,
            pos: Vec3::new(0.0, -12.0, 80.0), rot: rot_inv, comment: "inverted".into(),
        };
        let a_inv = analyze_connections(&[tb.clone(), arm_inv], &db, "tb_inv", true, false);
        assert!(a_inv.findings.iter().any(|f| f.code == "TOWBALL_SOCKET_ORIENTATION"), "Inverted 31794 MUST fail!");
        assert!(!a_inv.verified_pairs.contains(&(0, 1)), "Inverted 31794 must NOT be verified!");

        // 3. Sideways 90° (rot_z(-90): open mouth faces +X, stem enters solid side wall!) -> MUST ERROR!
        let rot_side = Mat3([[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]);
        let arm_side = PlacedPart {
            idx: 1, submodel: "s".into(), part: "31794".into(), color: 71,
            pos: Vec3::new(0.0, -12.0, 80.0), rot: rot_side, comment: "sideways".into(),
        };
        let a_side = analyze_connections(&[tb, arm_side], &db, "tb_side", true, false);
        assert!(a_side.findings.iter().any(|f| f.code == "TOWBALL_SOCKET_ORIENTATION"), "Sideways 31794 MUST fail!");
    }

    #[test]
    fn test_stability_pin_segment_underfilled_thin_beam() {
        let db = test_db();
        // 32316 (1L thick) + 2780 (1L+1L pin along X) + 32017 (0.5L thin beam along X) -> 10/18 LDU filled -> MUST ERROR!
        let rot_beam_x = Mat3([[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]);
        let p_thin = vec![
            PlacedPart { idx: 0, submodel: "f".into(), part: "32316".into(), color: 2, pos: Vec3::new(0.0, 0.0, 0.0), rot: rot_beam_x, comment: "thick 1L".into() },
            PlacedPart { idx: 1, submodel: "f".into(), part: "2780".into(), color: 0, pos: Vec3::new(10.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "pin".into() },
            PlacedPart { idx: 2, submodel: "f".into(), part: "32017".into(), color: 72, pos: Vec3::new(20.0, 0.0, 0.0), rot: rot_beam_x, comment: "thin 0.5L".into() },
        ];
        let a_thin = analyze_connections(&p_thin, &db, "thin_slop", false, false);
        let s_thin = run_stability_audit(&p_thin, &a_thin, &db, None);
        assert!(
            s_thin.errors().iter().any(|f| f.code == "PIN_SEGMENT_UNDERFILLED"),
            "0.5L thin beam floating on 1L pin must trigger PIN_SEGMENT_UNDERFILLED! got {:?}",
            s_thin.findings
        );

        // Replacing 32017 with full 1L 32316 must clear PIN_SEGMENT_UNDERFILLED!
        let mut p_full = p_thin;
        p_full[2].part = "32316".into();
        let a_full = analyze_connections(&p_full, &db, "full_1l", false, false);
        let s_full = run_stability_audit(&p_full, &a_full, &db, None);
        assert!(
            s_full.findings.iter().all(|f| f.code != "PIN_SEGMENT_UNDERFILLED"),
            "Full 1L beam on 1L pin must pass! got {:?}",
            s_full.findings
        );
    }

    #[test]
    fn test_stability_axle_excessive_play() {
        let db = test_db();
        let rot_beam_x = Mat3([[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]);
        let rot_gear_x = Mat3([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]]);
        // Bearing beam at X=0 (-10..+10) + 5L axle (-50..+50) + gear at X=+30 (+20..+40, 10 LDU gap!) + bush at X=-30 (-40..-20, 10 LDU gap!) = 20 LDU play!
        let p_play = vec![
            PlacedPart { idx: 0, submodel: "f".into(), part: "32316".into(), color: 2, pos: Vec3::new(0.0, 0.0, 0.0), rot: rot_beam_x, comment: "bearing".into() },
            PlacedPart { idx: 1, submodel: "f".into(), part: "32523".into(), color: 2, pos: Vec3::new(0.0, 0.0, 40.0), rot: rot_beam_x, comment: "anchor".into() },
            PlacedPart { idx: 2, submodel: "f".into(), part: "2780".into(), color: 0, pos: Vec3::new(0.0, 0.0, 20.0), rot: Mat3::IDENTITY, comment: "pin".into() },
            PlacedPart { idx: 3, submodel: "s".into(), part: "32073".into(), color: 71, pos: Vec3::new(0.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "5L shaft".into() },
            PlacedPart { idx: 4, submodel: "s".into(), part: "94925".into(), color: 72, pos: Vec3::new(30.0, 0.0, 0.0), rot: rot_gear_x, comment: "gear".into() },
            PlacedPart { idx: 5, submodel: "s".into(), part: "3713".into(), color: 71, pos: Vec3::new(-30.0, 0.0, 0.0), rot: rot_gear_x, comment: "bush".into() },
        ];
        let a_play = analyze_connections(&p_play, &db, "loose_play", false, false);
        let s_play = run_stability_audit(&p_play, &a_play, &db, None);
        assert!(
            s_play.errors().iter().any(|f| f.code == "AXLE_EXCESSIVE_PLAY"),
            "20 LDU shaft play must trigger AXLE_EXCESSIVE_PLAY! got {:?}",
            s_play.findings
        );

        // Move gear to X=+20 (+10..+30) and bush to X=-20 (-30..-10) -> 0 LDU play -> MUST PASS!
        let mut p_snug = p_play;
        p_snug[4].pos.x = 20.0;
        p_snug[5].pos.x = -20.0;
        let a_snug = analyze_connections(&p_snug, &db, "snug_play", false, false);
        let s_snug = run_stability_audit(&p_snug, &a_snug, &db, None);
        assert!(
            s_snug.findings.iter().all(|f| f.code != "AXLE_EXCESSIVE_PLAY"),
            "0 LDU snug shaft must pass! got {:?}",
            s_snug.findings
        );
    }

    #[test]
    fn test_stability_single_pin_overload_vs_light_deco() {
        let db = test_db();
        let rot_beam_x = Mat3([[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]);
        let rot_y90 = Mat3([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]]);
        // Lightweight decorative bracket (3 small parts, short lever, ~2g) on 1 friction pin -> MUST NOT error!
        let p_deco = vec![
            PlacedPart { idx: 0, submodel: "f".into(), part: "32278".into(), color: 2, pos: Vec3::new(0.0, 0.0, 0.0), rot: rot_beam_x, comment: "rail".into() },
            PlacedPart { idx: 1, submodel: "f".into(), part: "32523".into(), color: 2, pos: Vec3::new(20.0, 0.0, 0.0), rot: rot_beam_x, comment: "tie".into() },
            PlacedPart { idx: 2, submodel: "f".into(), part: "2780".into(), color: 0, pos: Vec3::new(10.0, 0.0, -20.0), rot: Mat3::IDENTITY, comment: "t1".into() },
            PlacedPart { idx: 3, submodel: "f".into(), part: "2780".into(), color: 0, pos: Vec3::new(10.0, 0.0, 20.0), rot: Mat3::IDENTITY, comment: "t2".into() },
            PlacedPart { idx: 4, submodel: "f".into(), part: "2780".into(), color: 0, pos: Vec3::new(-10.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "deco pin".into() },
            PlacedPart { idx: 5, submodel: "f".into(), part: "3700".into(), color: 0, pos: Vec3::new(-20.0, -10.0, 0.0), rot: rot_y90, comment: "headlight base".into() },
            PlacedPart { idx: 6, submodel: "f".into(), part: "3024".into(), color: 0, pos: Vec3::new(-20.0, -18.0, 10.0), rot: Mat3::IDENTITY, comment: "headlight spacer".into() },
            PlacedPart { idx: 7, submodel: "f".into(), part: "6141".into(), color: 47, pos: Vec3::new(-20.0, -26.0, 10.0), rot: Mat3::IDENTITY, comment: "lamp".into() },
        ];
        let a_deco = analyze_connections(&p_deco, &db, "light_deco", false, false);
        assert!(a_deco.errors().is_empty(), "Deco fixture must be connected: {:?}", a_deco.errors());
        let s_deco = run_stability_audit(&p_deco, &a_deco, &db, None);
        assert!(
            s_deco.errors().is_empty() && s_deco.warnings().is_empty(),
            "Lightweight deco on 1 friction pin should pass cleanly! got {:?}",
            s_deco.findings
        );

        // Heavy long cantilevered mower boom (~180 LDU reach + actuated load) on 1 friction pin -> MUST ERROR!
        let mut p_heavy = p_deco;
        p_heavy[5].comment = "mower cutter root".into();
        p_heavy[6] = PlacedPart { idx: 6, submodel: "f".into(), part: "4477".into(), color: 4, pos: Vec3::new(-20.0, -18.0, -80.0), rot: rot_y90, comment: "mower bar 1x10".into() };
        p_heavy[7] = PlacedPart { idx: 7, submodel: "f".into(), part: "3032".into(), color: 4, pos: Vec3::new(-10.0, -26.0, -140.0), rot: Mat3::IDENTITY, comment: "mower outer weight".into() };
        let a_heavy = analyze_connections(&p_heavy, &db, "heavy_cantilever", false, false);
        assert!(a_heavy.errors().is_empty(), "Heavy fixture must be connected: {:?}", a_heavy.errors());
        let s_heavy = run_stability_audit(&p_heavy, &a_heavy, &db, None);
        assert!(
            s_heavy.errors().iter().any(|f| f.code == "SINGLE_PIN_OVERLOAD"),
            "Heavy actuated long cantilever on 1 pin must trigger SINGLE_PIN_OVERLOAD! got {:?}",
            s_heavy.findings
        );
    }

    #[test]
    fn test_stability_stud_throat_peel_and_colinear_pin_hinge() {
        let db = test_db();
        // 1. Synthetic bad fixture: heavy cantilevered bonnet resting on ONLY 2 colinear pins + 2 hollow 15573 jumpers
        let rot_y90 = Mat3([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]]);
        let bad = vec![
            // Rigid 5x7 Technic frame 64179 (outer side holes along X at X=±40, Z=-40, 0, +40)
            PlacedPart { idx: 0, submodel: "f".into(), part: "64179".into(), color: 0, pos: Vec3::new(0.0, 0.0, 0.0), rot: Mat3::IDENTITY, comment: "frame".into() },
            // Two colinear pins at Z=-40 into 6541 bricks at X=±60
            PlacedPart { idx: 1, submodel: "f".into(), part: "2780".into(), color: 0, pos: Vec3::new(-50.0, 0.0, -40.0), rot: Mat3::IDENTITY, comment: "cowl pin L".into() },
            PlacedPart { idx: 2, submodel: "f".into(), part: "2780".into(), color: 0, pos: Vec3::new(50.0, 0.0, -40.0), rot: Mat3::IDENTITY, comment: "cowl pin R".into() },
            PlacedPart { idx: 3, submodel: "f".into(), part: "6541".into(), color: 2, pos: Vec3::new(-60.0, -10.0, -40.0), rot: rot_y90, comment: "cowl brick L".into() },
            PlacedPart { idx: 4, submodel: "f".into(), part: "6541".into(), color: 2, pos: Vec3::new(60.0, -10.0, -40.0), rot: rot_y90, comment: "cowl brick R".into() },
            // Narrow 2-jumper throat carrying long forward bonnet plates
            PlacedPart { idx: 5, submodel: "f".into(), part: "15573".into(), color: 2, pos: Vec3::new(-50.0, -18.0, -40.0), rot: Mat3::IDENTITY, comment: "jumper L".into() },
            PlacedPart { idx: 6, submodel: "f".into(), part: "15573".into(), color: 2, pos: Vec3::new(50.0, -18.0, -40.0), rot: Mat3::IDENTITY, comment: "jumper R".into() },
            PlacedPart { idx: 7, submodel: "f".into(), part: "3795".into(), color: 2, pos: Vec3::new(0.0, -26.0, -50.0), rot: Mat3::IDENTITY, comment: "cowl deck 2x6".into() },
            PlacedPart { idx: 8, submodel: "f".into(), part: "4477".into(), color: 2, pos: Vec3::new(-30.0, -34.0, -150.0), rot: rot_y90, comment: "bonnet long L 1x10".into() },
            PlacedPart { idx: 9, submodel: "f".into(), part: "4477".into(), color: 2, pos: Vec3::new(30.0, -34.0, -150.0), rot: rot_y90, comment: "bonnet long R 1x10".into() },
            PlacedPart { idx: 10, submodel: "f".into(), part: "3032".into(), color: 2, pos: Vec3::new(0.0, -42.0, -210.0), rot: Mat3::IDENTITY, comment: "bonnet heavy nose 4x6".into() },
            PlacedPart { idx: 11, submodel: "f".into(), part: "3032".into(), color: 2, pos: Vec3::new(0.0, -50.0, -210.0), rot: Mat3::IDENTITY, comment: "bonnet heavy nose top 4x6".into() },
            PlacedPart { idx: 12, submodel: "f".into(), part: "3032".into(), color: 2, pos: Vec3::new(0.0, -58.0, -210.0), rot: Mat3::IDENTITY, comment: "bonnet heavy nose cap 4x6".into() },
            PlacedPart { idx: 13, submodel: "f".into(), part: "3032".into(), color: 2, pos: Vec3::new(0.0, -66.0, -210.0), rot: Mat3::IDENTITY, comment: "bonnet heavy hood 4x6".into() },
            PlacedPart { idx: 14, submodel: "f".into(), part: "3032".into(), color: 2, pos: Vec3::new(0.0, -74.0, -210.0), rot: Mat3::IDENTITY, comment: "bonnet heavy grille 4x6".into() },
            PlacedPart { idx: 15, submodel: "f".into(), part: "3032".into(), color: 2, pos: Vec3::new(0.0, -82.0, -210.0), rot: Mat3::IDENTITY, comment: "bonnet heavy shroud 4x6".into() },
            PlacedPart { idx: 16, submodel: "f".into(), part: "3032".into(), color: 2, pos: Vec3::new(0.0, -90.0, -210.0), rot: Mat3::IDENTITY, comment: "bonnet heavy crown 4x6".into() },
            PlacedPart { idx: 17, submodel: "f".into(), part: "3032".into(), color: 2, pos: Vec3::new(0.0, -98.0, -210.0), rot: Mat3::IDENTITY, comment: "bonnet heavy badge 4x6".into() },
        ];
        let a_bad = analyze_connections(&bad, &db, "bad_cowl", false, false);
        assert!(a_bad.errors().is_empty(), "Synthetic cowl fixture must be connected: {:?}", a_bad.errors());
        let s_bad = run_stability_audit(&bad, &a_bad, &db, None);
        assert!(
            s_bad.errors().iter().any(|f| f.code == "STUD_THROAT_PEEL"),
            "Narrow 2-jumper heavy bonnet must trigger STUD_THROAT_PEEL! got {:?}",
            s_bad.findings
        );
        assert!(
            s_bad.errors().iter().any(|f| f.code == "COLINEAR_PIN_HINGE"),
            "Heavy bonnet on 2 colinear pins must trigger COLINEAR_PIN_HINGE! got {:?}",
            s_bad.findings
        );

        // 2. Regression check on the reinforced Fendt Dieselross tractor: 0 ERRORs & 0 deco false positives!
        let root = Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap().parent().unwrap();
        let mpd = root.join("fendt_dieselross/models/fendt_dieselross.mpd");
        let rig_p = root.join("docs/fendt_dieselross/data/rig_tractor.json");
        let doc = MpdDoc::parse_file(&mpd).expect("parse mpd");
        let parts = doc.flatten();
        let rj = parse_json(&fs::read_to_string(&rig_p).expect("rig")).expect("json");
        let mobile = extract_declared_mobile_submodels(&rj);
        let audit = analyze_connections(&parts, &db, "tractor", false, false);
        let stab = run_stability_audit(&parts, &audit, &db, Some(&mobile));
        assert!(
            stab.errors().is_empty(),
            "Reinforced Fendt Dieselross tractor must have 0 stability ERRORs! got {:?}",
            stab.errors()
        );
        assert!(
            stab.findings.iter().all(|f| !f.message.contains("Headlight") && !f.message.contains("Footplate")),
            "Lightweight deco (Headlights/Footplates) must NOT be flagged by force-weighted stability! got {:?}",
            stab.findings
        );
    }
}
