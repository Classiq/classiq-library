#!/bin/bash

# usage: update_single_notebook.sh <notebook path> [--links-only]
# exits with non-zero if the notebook failed to execute, or if its links failed to update

SCRIPT_DIR="$(realpath "$(dirname "$0")")"
PATCH_DIR="$SCRIPT_DIR/patch_notebook"

source "$SCRIPT_DIR/utils/common.sh"
source "$SCRIPT_DIR/utils/jupyter_utils.sh"

parse_args() {
  if [[ ! -f "$1" ]]; then
    echo "Error: notebook '$1' doesn't exist. usage: $0 <notebook path> [--links-only]" >&2
    return 1
  fi

  notebook_path="$(realpath "$1")"
  notebook_label="\"$1\"" # for the logs - the path as it was given, which is usually shorter
  is_links_only=$(as_bool has_flag --links-only "$@")
}

# usage: update_from_copy <exit code of the execution>
# replaces the notebook with its executed copy, or, in links-only mode, takes only the links from it
update_from_copy() {
  local status=$1

  if [[ $status -ne 0 ]]; then
    echo "[!] Not updating $notebook_label, since its execution failed (exit code $status)" >&2
    return "$status"
  fi

  if [[ "$is_links_only" != true ]]; then
    mv "$copy_path" "$notebook_path"
  elif ! "$PATCH_DIR/update_links.py" "$notebook_path" "$copy_path"; then
    echo "[!] Couldn't update the links of $notebook_label. you may update all of its outputs instead (not links-only)" >&2
    return 1
  fi
}

main() {
  parse_args "$@" || exit 1
  assert_python3_kernel_exists || exit 2
  export_notebook_execution_env

  # we execute a copy, and change the notebook only after the execution succeeded
  # so that an interrupted run (e.g. by ctrl-c) leaves the notebook as it was, and at most a (gitignored) copy next to it
  copy_path="$(copy_notebook "$notebook_path")" || exit 3
  "$PATCH_DIR/injected_cells.py" add "$copy_path"

  time_it "$notebook_label" execute_notebook_inplace "$copy_path"
  local status=$?
  "$PATCH_DIR/injected_cells.py" remove "$copy_path"

  update_from_copy $status
  status=$?
  rm -f "$copy_path"
  return $status
}

main "$@"
