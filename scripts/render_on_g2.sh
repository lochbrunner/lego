#!/usr/bin/env bash
# Turnkey GCP G2 (NVIDIA L4 GPU) Blender Cycles render runner with guaranteed auto-deletion.
#
# Provisions a Spot g2-standard-4 (1x NVIDIA L4), installs Blender + ImportLDraw + LDraw parts,
# renders the Fendt Dieselross F24 + implements using Cycles OptiX GPU acceleration, downloads
# renders & instruction step images back into this repo, and IMMEDIATELY deletes the VM.
#
# Three independent shutdown / deletion safeguards guarantee no VM is left running:
#   1. Local EXIT / INT / TERM / HUP trap immediately deletes the VM upon completion, error, or Ctrl+C.
#   2. GCP-native --max-run-duration + --instance-termination-action=DELETE deletes the VM even if your
#      local machine disconnects, sleeps, or crashes.
#   3. In-VM boot idle watchdog & post-render shutdown timer power off the VM automatically if SSH drops.
#
# Usage:
#   ./scripts/render_on_g2.sh --project MY_GCP_PROJECT
#   ./scripts/render_on_g2.sh --project MY_GCP_PROJECT --jobs tractor,implements --samples 64
#   ./scripts/render_on_g2.sh --project MY_GCP_PROJECT --cleanup-stale
#   ./scripts/render_on_g2.sh --dry-run

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

PROJECT="${GCP_PROJECT:-}"
ZONE="${GCP_ZONE:-us-central1-a}"
MACHINE_TYPE="${GCP_MACHINE_TYPE:-g2-standard-4}"
PROVISIONING="SPOT"
MAX_DURATION="${GCP_MAX_DURATION:-90m}"
BOOT_IDLE_MIN="${GCP_BOOT_IDLE_MIN:-20}"
POST_RENDER_POWEROFF_MIN="${GCP_POST_RENDER_POWEROFF_MIN:-5}"
JOBS="all"
SAMPLES="64"
BLENDER_VERSION="${BLENDER_VERSION:-4.3.2}"
BLENDER_URL="${BLENDER_URL:-}"
IMPORTLDRAW_URL="${IMPORTLDRAW_URL:-https://github.com/TobyLobster/ImportLDraw/archive/refs/heads/master.zip}"
LDRAW_URL="${LDRAW_URL:-https://library.ldraw.org/library/updates/complete.zip}"
IMAGE_FAMILY="${GCP_IMAGE_FAMILY:-ubuntu-accelerator-2404-amd64-with-nvidia-570}"
IMAGE_PROJECT="${GCP_IMAGE_PROJECT:-ubuntu-os-accelerator-images}"
BOOT_DISK_SIZE="${GCP_BOOT_DISK_SIZE:-60GB}"
CLEANUP_STALE="0"
REBUILD_DOCS="0"
DRY_RUN="0"

usage() {
  cat <<'EOF'
Usage: scripts/render_on_g2.sh [options]

Options:
  --project ID             GCP project ID (defaults to gcloud config project)
  --zone ZONE              GCP zone with NVIDIA L4 / g2 capacity (default: us-central1-a)
  --machine-type TYPE      Machine type (default: g2-standard-4 = 4 vCPU, 16 GB RAM, 1x L4 GPU)
  --standard               Use on-demand instead of Spot (still auto-deleted via max-run-duration)
  --max-duration DUR       Hard GCP VM lifetime before auto-DELETE (default: 90m)
  --jobs LIST              Comma-separated subset of: tractor,implements,instructions,video,all (default: all)
  --samples N              Cycles samples for implement renders (default: 64)
  --blender-version VER    Blender release to install on VM (default: 4.3.2)
  --blender-url URL        Override full Blender Linux x64 .tar.xz download URL
  --image-family FAM       GCP GPU VM image family (default: ubuntu-accelerator-2404-amd64-with-nvidia-570)
  --image-project PROJ     GCP GPU VM image project (default: ubuntu-os-accelerator-images)
  --rebuild-docs           Run python3 fendt_dieselross/build_docs.py locally after downloading renders
  --cleanup-stale          Delete any leftover lego-blender-g2-* VMs in the project and exit
  --dry-run                Print exact commands without provisioning a VM
  -h, --help               Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="$2"; shift 2 ;;
    --zone) ZONE="$2"; shift 2 ;;
    --machine-type) MACHINE_TYPE="$2"; shift 2 ;;
    --standard) PROVISIONING="STANDARD"; shift ;;
    --max-duration) MAX_DURATION="$2"; shift 2 ;;
    --jobs) JOBS="$2"; shift 2 ;;
    --samples) SAMPLES="$2"; shift 2 ;;
    --blender-version) BLENDER_VERSION="$2"; shift 2 ;;
    --blender-url) BLENDER_URL="$2"; shift 2 ;;
    --image-family) IMAGE_FAMILY="$2"; shift 2 ;;
    --image-project) IMAGE_PROJECT="$2"; shift 2 ;;
    --rebuild-docs) REBUILD_DOCS="1"; shift ;;
    --cleanup-stale) CLEANUP_STALE="1"; shift ;;
    --dry-run) DRY_RUN="1"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$BLENDER_URL" ]]; then
  BLENDER_MAJOR_MINOR="$(echo "$BLENDER_VERSION" | awk -F. '{print $1"."$2}')"
  BLENDER_URL="https://download.blender.org/release/Blender${BLENDER_MAJOR_MINOR}/blender-${BLENDER_VERSION}-linux-x64.tar.xz"
fi

if ! command -v gcloud >/dev/null 2>&1; then
  echo "ERROR: gcloud CLI is not installed or not on PATH." >&2
  exit 1
fi

if [[ -z "$PROJECT" && "$DRY_RUN" != "1" ]]; then
  PROJECT="$(gcloud config get-value project 2>/dev/null || true)"
fi
if [[ -z "$PROJECT" ]]; then
  if [[ "$DRY_RUN" == "1" ]]; then
    PROJECT="<YOUR_GCP_PROJECT>"
  else
    echo "ERROR: No GCP project configured. Pass --project <ID> or run 'gcloud config set project <ID>'." >&2
    exit 1
  fi
fi

if [[ "$CLEANUP_STALE" == "1" ]]; then
  echo "[cleanup-stale] Checking for any lego-blender-g2-* VMs in project '${PROJECT}'..."
  if [[ "$DRY_RUN" == "1" ]]; then
    echo "DRY-RUN: gcloud compute instances list --project='${PROJECT}' --filter='name~^lego-blender-g2-'"
    exit 0
  fi
  STALE="$(gcloud compute instances list --project="$PROJECT" --filter='name~^lego-blender-g2-' --format='value(name,zone)' || true)"
  if [[ -z "$STALE" ]]; then
    echo "[cleanup-stale] No leftover lego-blender-g2-* VMs found."
    exit 0
  fi
  while read -r sname szone; do
    [[ -z "$sname" ]] && continue
    echo "[cleanup-stale] Deleting ${sname} in ${szone}..."
    gcloud compute instances delete "$sname" --project="$PROJECT" --zone="$szone" --quiet
  done <<< "$STALE"
  echo "[cleanup-stale] Done."
  exit 0
fi

# Validate requested jobs
IFS=',' read -r -a JOB_LIST <<< "$JOBS"
for j in "${JOB_LIST[@]}"; do
  case "$j" in
    all|tractor|implements|instructions|video) ;;
    *) echo "ERROR: Invalid job '$j' (expected: all, tractor, implements, instructions, video)" >&2; exit 2 ;;
  esac
done

RUN_ID="$(date -u +%Y%m%d-%H%M%S)-$RANDOM"
VM_NAME="lego-blender-g2-${RUN_ID}"
VM_CREATED="0"
LOCAL_TAR="/tmp/${VM_NAME}-src.tar.gz"
LOCAL_OUT_TAR="/tmp/${VM_NAME}-out.tar.gz"

cleanup() {
  local exit_code=$?
  trap - EXIT INT TERM HUP
  rm -f "$LOCAL_TAR" "$LOCAL_OUT_TAR" 2>/dev/null || true
  if [[ "$VM_CREATED" == "1" ]]; then
    echo ""
    echo "[cleanup] Immediately deleting GCP VM '${VM_NAME}' (${ZONE}) so it cannot incur idle charges..."
    local attempt
    for attempt in 1 2 3; do
      if gcloud compute instances delete "$VM_NAME" \
          --project="$PROJECT" \
          --zone="$ZONE" \
          --quiet; then
        echo "[cleanup] VM '${VM_NAME}' deleted cleanly."
        VM_CREATED="0"
        break
      fi
      echo "[cleanup] Retry ${attempt}/3 deleting '${VM_NAME}'..." >&2
      sleep 5
    done
    if [[ "$VM_CREATED" == "1" ]]; then
      echo "WARNING: Failed to verify deletion of '${VM_NAME}'. Delete manually ASAP:" >&2
      echo "  gcloud compute instances delete ${VM_NAME} --project=${PROJECT} --zone=${ZONE} --quiet" >&2
    fi
  fi
  exit "$exit_code"
}
trap cleanup EXIT INT TERM HUP

# Boot startup watchdog: if SSH never connects / cancels it, VM shuts itself off after BOOT_IDLE_MIN.
STARTUP_SCRIPT="#!/usr/bin/env bash
set -e
shutdown -P +${BOOT_IDLE_MIN} 'Auto-shutdown: idle G2 Blender render VM watchdog' || true
"

CREATE_CMD=(
  gcloud compute instances create "$VM_NAME"
  --project="$PROJECT"
  --zone="$ZONE"
  --machine-type="$MACHINE_TYPE"
  --accelerator="type=nvidia-l4,count=1"
  --maintenance-policy=TERMINATE
  --provisioning-model="$PROVISIONING"
  --max-run-duration="$MAX_DURATION"
  --instance-termination-action=DELETE
  --image-family="$IMAGE_FAMILY"
  --image-project="$IMAGE_PROJECT"
  --boot-disk-size="$BOOT_DISK_SIZE"
  --boot-disk-type=pd-balanced
  --labels="purpose=lego-blender-render,auto-delete=true"
  --metadata="startup-script=${STARTUP_SCRIPT}"
  --quiet
)

if [[ "$DRY_RUN" == "1" ]]; then
  echo "=== DRY RUN ==="
  echo "Repo root     : ${REPO_ROOT}"
  echo "VM name       : ${VM_NAME}"
  echo "Jobs          : ${JOBS} (samples=${SAMPLES})"
  echo "Blender URL   : ${BLENDER_URL}"
  echo "Safeguards    : local EXIT/INT/TERM delete trap + GCP --max-run-duration=${MAX_DURATION} DELETE + in-VM shutdown watchdog"
  echo ""
  echo "Provision command:"
  printf '  %q ' "${CREATE_CMD[@]}"
  echo ""
  echo ""
  echo "Cleanup command (always runs on exit):"
  echo "  gcloud compute instances delete ${VM_NAME} --project=${PROJECT} --zone=${ZONE} --quiet"
  exit 0
fi

# Verify gcloud auth before provisioning
if ! gcloud auth list --filter=status:ACTIVE --format='value(account)' | grep -q .; then
  echo "ERROR: No active gcloud account. Run 'gcloud auth login' first." >&2
  exit 1
fi

echo "[1/6] Packaging minimal repo sources for upload..."
tar -czf "$LOCAL_TAR" -C "$REPO_ROOT" \
  lib \
  fendt_dieselross/build.py \
  fendt_dieselross/fendt \
  fendt_dieselross/implements \
  fendt_dieselross/models \
  fendt_dieselross/rig_tractor.py \
  fendt_dieselross/rig_implements.py \
  fendt_dieselross/render_instructions.py \
  fendt_dieselross/render_video.py

echo "[2/6] Provisioning ${PROVISIONING} ${MACHINE_TYPE} (1x NVIDIA L4) '${VM_NAME}' in ${ZONE} (hard auto-DELETE after ${MAX_DURATION})..."
VM_CREATED="1"
"${CREATE_CMD[@]}"

echo "[3/6] Waiting for SSH on '${VM_NAME}'..."
for i in $(seq 1 30); do
  if gcloud compute ssh "$VM_NAME" --project="$PROJECT" --zone="$ZONE" --quiet --command="true" >/dev/null 2>&1; then
    break
  fi
  if [[ "$i" -eq 30 ]]; then
    echo "ERROR: Timed out waiting for SSH on '${VM_NAME}'." >&2
    exit 1
  fi
  sleep 5
done

echo "[4/6] Uploading repo sources to '${VM_NAME}'..."
gcloud compute scp "$LOCAL_TAR" "${VM_NAME}:~/repo_src.tar.gz" \
  --project="$PROJECT" --zone="$ZONE" --quiet

echo "[5/6] Installing Blender + ImportLDraw + LDraw & running GPU OptiX renders (jobs=${JOBS})..."
REMOTE_SCRIPT="$(cat <<EOF
set -euo pipefail

# Always schedule an in-VM poweroff on script exit (gives local scp ${POST_RENDER_POWEROFF_MIN}m to fetch outputs,
# and guarantees the VM powers off immediately even if the SSH connection drops mid-run!)
arm_poweroff() {
  sudo shutdown -P +${POST_RENDER_POWEROFF_MIN} "LEGO Blender render finished or exited; auto-poweroff" || true
}
trap arm_poweroff EXIT

# Cancel initial boot idle timer while actively rendering
sudo shutdown -c || true

echo "=== GPU check ==="
nvidia-smi || true

echo "=== Installing system packages ==="
sudo apt-get update -qq
sudo apt-get install -y -qq curl unzip xz-utils libx11-6 libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libglu1-mesa libsm6 libxkbcommon0 libegl1 >/dev/null

echo "=== Extracting repo ==="
mkdir -p ~/lego
tar -xzf ~/repo_src.tar.gz -C ~/lego

echo "=== Installing Blender ${BLENDER_VERSION} ==="
if [[ ! -x ~/blender/blender ]]; then
  curl -fsSL "${BLENDER_URL}" -o /tmp/blender.tar.xz
  mkdir -p ~/blender
  tar -xf /tmp/blender.tar.xz -C ~/blender --strip-components=1
  rm -f /tmp/blender.tar.xz
fi
BLENDER=~/blender/blender
"\$BLENDER" --version

echo "=== Installing LDraw complete parts library ==="
if [[ ! -d ~/ldraw/parts ]]; then
  curl -fsSL "${LDRAW_URL}" -o /tmp/ldraw_complete.zip
  unzip -q -o /tmp/ldraw_complete.zip -d ~
  rm -f /tmp/ldraw_complete.zip
fi

echo "=== Installing ImportLDraw Blender addon ==="
curl -fsSL "${IMPORTLDRAW_URL}" -o /tmp/importldraw.zip
rm -rf /tmp/importldraw_src && mkdir -p /tmp/importldraw_src
unzip -q /tmp/importldraw.zip -d /tmp/importldraw_src
ADDON_SRC="\$(find /tmp/importldraw_src -maxdepth 3 -type f -name '__init__.py' -exec dirname {} \; | head -n 1)"
BLENDER_USER_ADDONS="\$("\$BLENDER" --background --python-expr "import bpy; print(bpy.utils.user_resource('SCRIPTS', path='addons', create=True))" | tail -n 1)"
mkdir -p "\$BLENDER_USER_ADDONS"
rm -rf "\$BLENDER_USER_ADDONS/io_scene_importldraw"
cp -r "\$ADDON_SRC" "\$BLENDER_USER_ADDONS/io_scene_importldraw"
rm -rf /tmp/importldraw.zip /tmp/importldraw_src

cd ~/lego
export CYCLES_DEVICE=OPTIX

run_job() {
  case "\$1" in
    tractor)
      echo ">>> Running fendt_dieselross/rig_tractor.py (OptiX GPU)..."
      "\$BLENDER" --background --python fendt_dieselross/rig_tractor.py
      ;;
    implements)
      echo ">>> Running fendt_dieselross/rig_implements.py -- all --samples ${SAMPLES} (OptiX GPU)..."
      "\$BLENDER" --background --python fendt_dieselross/rig_implements.py -- all --samples "${SAMPLES}"
      ;;
    instructions)
      echo ">>> Running fendt_dieselross/render_instructions.py (OptiX GPU)..."
      "\$BLENDER" --background --python fendt_dieselross/render_instructions.py
      ;;
    video)
      if [[ ! -f fendt_dieselross/sim/fendt_dieselross_rigged.blend ]]; then
        echo ">>> Building fendt_dieselross_rigged.blend first for video..."
        "\$BLENDER" --background --python fendt_dieselross/rig_tractor.py
      fi
      echo ">>> Running fendt_dieselross/render_video.py (OptiX GPU)..."
      "\$BLENDER" --background fendt_dieselross/sim/fendt_dieselross_rigged.blend --python fendt_dieselross/render_video.py
      ;;
  esac
}

if [[ "${JOBS}" == "all" ]]; then
  for j in tractor implements instructions video; do
    run_job "\$j"
  done
else
  IFS=',' read -r -a JARR <<< "${JOBS}"
  for j in "\${JARR[@]}"; do
    run_job "\$j"
  done
fi

echo "=== Packaging rendered outputs ==="
OUT_PATHS=()
[[ -d fendt_dieselross/renders ]] && OUT_PATHS+=(fendt_dieselross/renders)
[[ -d docs/fendt_dieselross/img ]] && OUT_PATHS+=(docs/fendt_dieselross/img)
[[ -f docs/fendt_dieselross/data/instructions.json ]] && OUT_PATHS+=(docs/fendt_dieselross/data/instructions.json)
tar -czf ~/render_outputs.tar.gz "\${OUT_PATHS[@]}"
ls -lh ~/render_outputs.tar.gz
EOF
)"

gcloud compute ssh "$VM_NAME" --project="$PROJECT" --zone="$ZONE" --quiet --command="$REMOTE_SCRIPT"

echo "[6/6] Downloading rendered outputs back into ${REPO_ROOT}..."
gcloud compute scp "${VM_NAME}:~/render_outputs.tar.gz" "$LOCAL_OUT_TAR" \
  --project="$PROJECT" --zone="$ZONE" --quiet

tar -xzf "$LOCAL_OUT_TAR" -C "$REPO_ROOT"
echo "Extracted renders into ${REPO_ROOT}/fendt_dieselross/renders/ and ${REPO_ROOT}/docs/fendt_dieselross/"

# Delete VM immediately (don't even wait for optional local build_docs.py!)
echo "Deleting VM '${VM_NAME}' immediately after download..."
gcloud compute instances delete "$VM_NAME" --project="$PROJECT" --zone="$ZONE" --quiet
VM_CREATED="0"

if [[ "$REBUILD_DOCS" == "1" ]]; then
  echo "Rebuilding GitHub Pages site + PDF manual locally..."
  python3 "${REPO_ROOT}/fendt_dieselross/build_docs.py"
else
  echo "Done! Next, refresh docs & PDF manual locally with:"
  echo "  python3 fendt_dieselross/build_docs.py"
fi
