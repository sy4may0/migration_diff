#!/bin/bash
SCRIPT_DIR=$(cd $(dirname $0); pwd)

use_sudo=0
while [ $# -gt 0 ]; do
  case "$1" in
    --sudo)
      use_sudo=1
      shift
      ;;
    --)
      shift
      break
      ;;
    -*)
      echo "unknown option: $1" >&2
      exit 1
      ;;
    *)
      break
      ;;
  esac
done

if [ $# -lt 4 ]; then
  echo "usage: $0 [--sudo] identifier source_address destination_address target_dir..." >&2
  exit 1
fi

remote_find=find
if [ "$use_sudo" -eq 1 ]; then
  remote_find="sudo find"
fi

_identifier=$1
_source_address=$2
_destination_address=$3
shift 3

DESTINATION_RESULT_DIR=$SCRIPT_DIR/raw_results/${_identifier}/destination
SOURCE_RESULT_DIR=$SCRIPT_DIR/raw_results/${_identifier}/source

# Create result directory
mkdir -p "$DESTINATION_RESULT_DIR"
mkdir -p "$SOURCE_RESULT_DIR"

quoted_target_dirs=$(printf '%q ' "$@")

# columns: path, mtime_epoch, size, owner, group (TAB separated)
gather() {
  local label=$1 address=$2 result_file=$3
  local rc=0

  ssh "$address" "${remote_find} ${quoted_target_dirs}-type f -printf '%p\t%T@\t%s\t%u\t%g\n'" > "$result_file" || rc=$?
  if [ "$rc" -ne 0 ]; then
    echo "ERROR: find failed on ${label} (${address}), exit code ${rc}: ${result_file}" >&2
    return 1
  fi

  if [ ! -s "$result_file" ]; then
    echo "WARNING: find returned no files on ${label} (${address}): ${result_file}" >&2
  fi
}

failed=0
gather destination "$_destination_address" "$DESTINATION_RESULT_DIR/ls_result.txt" || failed=1
gather source "$_source_address" "$SOURCE_RESULT_DIR/ls_result.txt" || failed=1
exit "$failed"
