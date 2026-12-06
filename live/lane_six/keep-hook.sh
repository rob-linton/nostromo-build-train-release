# L6 F6-capture hook (BASH_ENV): copy $WORK/f*.out + flow-calls to $L6KEEP before the test's EXIT trap deletes WORK
rm() {
  if [ "${1:-}" = -rf ] && [ -n "${2:-}" ] && [ -d "${2:-}" ] && [ -e "${2:-}/flow-calls" ] && [ -n "${L6KEEP:-}" ]; then
    mkdir -p "$L6KEEP"; cp -a "$2"/f*.out "$2"/flow-calls "$L6KEEP"/ 2>/dev/null; echo "KEEP-COPIED $2 -> $L6KEEP" >&2
  fi; command rm "$@"; }
