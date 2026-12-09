#!/usr/bin/env bash
# Live demo: launch all five gem5 experiments in parallel, show a progress
# board, then press 1-5 to step through that experiment's Matplotlib charts.
# Aimed at a ~12 minute talk. Prefer WSL/Linux for concurrent gem5 runs.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "${root}"

demo_dir="${root}/results/demo"
mkdir -p "${demo_dir}"

# Cap concurrent experiment runners. Each runner is one gem5 at a time.
# Default 3 suits ~16 GB machines; use MAX_PARALLEL=2 if memory is tight.
MAX_PARALLEL="${MAX_PARALLEL:-3}"
REFRESH_SECS="${REFRESH_SECS:-5}"

# Plotting/show_charts need Matplotlib. Prefer a local python3 that has it;
# otherwise try the Windows host interpreter from WSL, then a user pip install.
resolve_python() {
  if command -v python3 >/dev/null 2>&1 && python3 -c "import matplotlib" 2>/dev/null; then
    printf '%s\n' "python3"
    return
  fi
  if command -v python >/dev/null 2>&1 && python -c "import matplotlib" 2>/dev/null; then
    printf '%s\n' "python"
    return
  fi
  local candidate
  for candidate in /mnt/c/Users/*/AppData/Local/Programs/Python/Python3*/python.exe; do
    if [[ -x "${candidate}" ]] && "${candidate}" -c "import matplotlib" 2>/dev/null; then
      printf '%s\n' "${candidate}"
      return
    fi
  done
  echo "Matplotlib not found. Installing into the user site for python3…" >&2
  python3 -m pip install --user matplotlib
  printf '%s\n' "python3"
}

PYTHON="$(resolve_python)"
echo "Using Python for charts: ${PYTHON}"

# Windows python.exe wants Windows paths; Linux python3 wants Unix paths.
py_path() {
  local path="$1"
  if [[ "${PYTHON}" == *.exe || "${PYTHON}" == *.EXE ]]; then
    wslpath -w "${path}"
  else
    printf '%s\n' "${path}"
  fi
}

# id|title|runner|plot_script|docs_dir|results_dir|expected_runs|chart_names
EXPERIMENTS=(
  "1|L1D cache sensitivity|scripts/run-cache-sweep.sh|scripts/plot_cache_sensitivity.py|docs/cache-sensitivity|results/cache-sensitivity|6|exec_time.png l1d_miss_rate.png l2_accesses.png dram_reads.png cpi.png"
  "2|Physical register sensitivity|scripts/run-register-sweep.sh|scripts/plot_register_sensitivity.py|docs/register-sensitivity|results/register-sensitivity|16|cycles.png ipc.png full_registers.png"
  "3|FP32 vs INT8 comparison|scripts/run-precision-comparison.sh|scripts/analyze_precision.py|docs/precision-comparison|results/precision-comparison|2|performance.png instruction_mix.png cache.png logits.png"
  "4|Hardware-software L1D interaction|scripts/run-hw-sw-cache.sh|scripts/plot_hw_sw_cache.py|docs/hw-sw-cache|results/hw-sw-cache|6|cycles.png ipc.png l1d_misses.png l2_accesses.png sensitivity.png"
  "5|Cache blocking|scripts/run-cache-blocking.sh|scripts/plot_cache_blocking.py|docs/cache-blocking|results/cache-blocking|3|cycles.png cache.png"
)

field() {
  local row="$1"
  local index="$2"
  echo "${row}" | cut -d'|' -f"${index}"
}

is_pid_alive() {
  local pid="$1"
  [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null
}

experiment_state() {
  local id="$1"
  local pid_file="${demo_dir}/${id}.pid"
  local exit_file="${demo_dir}/${id}.exit"
  local pid=""

  if [[ -f "${pid_file}" ]]; then
    pid="$(cat "${pid_file}")"
  fi

  if is_pid_alive "${pid}"; then
    echo "running"
    return
  fi
  if [[ -f "${exit_file}" ]]; then
    if [[ "$(cat "${exit_file}")" == "0" ]]; then
      echo "done"
    else
      echo "failed"
    fi
    return
  fi
  if [[ -n "${pid}" ]]; then
    echo "failed"
    return
  fi
  echo "pending"
}

count_runs() {
  local id="$1"
  local total="$2"
  local log="${demo_dir}/${id}.log"
  local done=0
  if [[ -f "${log}" ]]; then
    done="$(grep -c '^===' "${log}" 2>/dev/null || true)"
  fi
  if [[ "${done}" -gt "${total}" ]]; then
    done="${total}"
  fi
  echo "${done}"
}

latest_run_line() {
  local id="$1"
  local log="${demo_dir}/${id}.log"
  if [[ -f "${log}" ]]; then
    grep '^===' "${log}" 2>/dev/null | tail -n 1 || echo "(starting…)"
  else
    echo "(starting…)"
  fi
}

elapsed_for() {
  local id="$1"
  local start_file="${demo_dir}/${id}.start"
  if [[ ! -f "${start_file}" ]]; then
    echo "0s"
    return
  fi
  local start now
  start="$(cat "${start_file}")"
  now="$(date +%s)"
  echo "$((now - start))s"
}

progress_bar() {
  local done="$1"
  local total="$2"
  local width=16
  local filled=0
  if [[ "${total}" -gt 0 ]]; then
    filled=$((done * width / total))
  fi
  local bar=""
  local i
  for ((i = 0; i < width; i++)); do
    if [[ "${i}" -lt "${filled}" ]]; then
      bar+="#"
    else
      bar+="-"
    fi
  done
  printf "[%s] %2d/%d" "${bar}" "${done}" "${total}"
}

count_running() {
  local row id n=0
  for row in "${EXPERIMENTS[@]}"; do
    id="$(field "${row}" 1)"
    if [[ "$(experiment_state "${id}")" == "running" ]]; then
      n=$((n + 1))
    fi
  done
  echo "${n}"
}

start_experiment() {
  local id="$1"
  local runner="$2"
  : > "${demo_dir}/${id}.log"
  date +%s > "${demo_dir}/${id}.start"
  rm -f "${demo_dir}/${id}.exit"
  (
    set +e
    bash "${runner}" >"${demo_dir}/${id}.log" 2>&1
    echo $? > "${demo_dir}/${id}.exit"
  ) &
  echo $! > "${demo_dir}/${id}.pid"
  echo "  started ${id} (pid $(cat "${demo_dir}/${id}.pid")) → ${runner}"
}

# Start queued experiments until MAX_PARALLEL runners are active.
pump_queue() {
  local row id runner
  for row in "${EXPERIMENTS[@]}"; do
    id="$(field "${row}" 1)"
    runner="$(field "${row}" 3)"
    if [[ -f "${demo_dir}/${id}.start" ]]; then
      continue
    fi
    if [[ "$(count_running)" -ge "${MAX_PARALLEL}" ]]; then
      break
    fi
    start_experiment "${id}" "${runner}"
  done
}

print_board() {
  pump_queue
  clear 2>/dev/null || true
  echo "============================================================"
  echo " Gem5 Inference Sim — live demo progress"
  echo " Concurrent runners: $(count_running)/${MAX_PARALLEL} (override with MAX_PARALLEL)"
  echo " Board auto-refreshes every 5s; type 1-5, s, or q at the prompt."
  echo "============================================================"
  printf "%-4s %-34s %-22s %-8s %-10s %s\n" "ID" "Experiment" "Progress" "Elapsed" "State" "Current run"
  echo "------------------------------------------------------------"
  local row id title total state done
  for row in "${EXPERIMENTS[@]}"; do
    id="$(field "${row}" 1)"
    title="$(field "${row}" 2)"
    total="$(field "${row}" 7)"
    if [[ ! -f "${demo_dir}/${id}.start" ]]; then
      state="queued"
      done=0
    else
      state="$(experiment_state "${id}")"
      done="$(count_runs "${id}" "${total}")"
      if [[ "${state}" == "done" ]]; then
        done="${total}"
      fi
    fi
    local current
    if [[ "${state}" == "queued" ]]; then
      current="(waiting for a free slot)"
    else
      current="$(latest_run_line "${id}")"
    fi
    printf "%-4s %-34s %-22s %-8s %-10s %s\n" \
      "${id}" \
      "${title:0:34}" \
      "$(progress_bar "${done}" "${total}")" \
      "$(elapsed_for "${id}")" \
      "${state}" \
      "${current}"
  done
  echo "------------------------------------------------------------"
}

print_menu() {
  echo
  echo " 1) L1D cache sensitivity"
  echo " 2) Physical register sensitivity"
  echo " 3) FP32 vs INT8 comparison"
  echo " 4) Hardware-software L1D interaction"
  echo " 5) Cache blocking"
  echo " s) Refresh progress board now"
  echo " q) Quit"
  echo
}

launch_all() {
  echo "Queueing five gem5 experiments (up to ${MAX_PARALLEL} run at once)…"
  pump_queue
  echo
}
wait_for_experiment() {
  local id="$1"
  local title="$2"
  local total="$3"
  local pid=""
  if [[ -f "${demo_dir}/${id}.pid" ]]; then
    pid="$(cat "${demo_dir}/${id}.pid")"
  fi

  while is_pid_alive "${pid}"; do
    print_board
    echo
    echo "Waiting for: ${title}"
    echo "Progress: $(progress_bar "$(count_runs "${id}" "${total}")" "${total}")  $(latest_run_line "${id}")"
    echo "(board refreshes every 5s)"
    sleep "${REFRESH_SECS}"
    if [[ -f "${demo_dir}/${id}.pid" ]]; then
      pid="$(cat "${demo_dir}/${id}.pid")"
    fi
  done
}

present_experiment() {
  local index="$1"
  local row="${EXPERIMENTS[$((index - 1))]}"
  local id title plot_script docs_dir results_dir total charts
  id="$(field "${row}" 1)"
  title="$(field "${row}" 2)"
  plot_script="$(field "${row}" 4)"
  docs_dir="$(field "${row}" 5)"
  results_dir="$(field "${row}" 6)"
  total="$(field "${row}" 7)"
  charts="$(field "${row}" 8)"

  wait_for_experiment "${id}" "${title}" "${total}"

  local state
  state="$(experiment_state "${id}")"
  if [[ "${state}" != "done" ]]; then
    echo
    echo "${title} failed (state=${state}). Last log lines:"
    tail -n 40 "${demo_dir}/${id}.log" || true
    echo
    read -r -p "Press Enter to return to the menu… " _
    return
  fi

  echo
  echo "Plotting ${title}…"
  "${PYTHON}" "$(py_path "${root}/${plot_script}")"

  mkdir -p "${docs_dir}"
  # Copy charts and CSVs from the results tree into docs for the talk folder.
  if [[ -d "${results_dir}" ]]; then
    for artifact in "${results_dir}"/*.{png,csv}; do
      [[ -f "${artifact}" ]] || continue
      cp -f "${artifact}" "${docs_dir}/"
    done
  fi

  echo
  echo "Charts for ${title}. Press Enter after each figure."
  # shellcheck disable=SC2086
  "${PYTHON}" "$(py_path "${root}/scripts/show_charts.py")" \
    "$(py_path "${root}/${docs_dir}")" ${charts}
}

any_running() {
  local row id
  for row in "${EXPERIMENTS[@]}"; do
    id="$(field "${row}" 1)"
    if [[ "$(experiment_state "${id}")" == "running" ]]; then
      return 0
    fi
  done
  return 1
}

launch_all

while true; do
  print_board
  print_menu
  choice=""
  set +e
  read -r -t "${REFRESH_SECS}" -p "Select [1-5, s, q] (auto-refresh 5s): " choice
  read_status=$?
  set -e
  # Timeout: refresh the board so progress stays live during the talk.
  if [[ "${read_status}" -ne 0 ]]; then
    continue
  fi
  case "${choice}" in
    1|2|3|4|5)
      present_experiment "${choice}"
      ;;
    s|S|"")
      ;;
    q|Q)
      if any_running; then
        echo "Experiments are still running in the background."
        read -r -p "Quit anyway? [y/N]: " ans
        if [[ "${ans}" != "y" && "${ans}" != "Y" ]]; then
          continue
        fi
      fi
      echo "Demo finished. Background logs: ${demo_dir}"
      exit 0
      ;;
    *)
      echo "Unknown choice: ${choice}"
      sleep 1
      ;;
  esac
done
