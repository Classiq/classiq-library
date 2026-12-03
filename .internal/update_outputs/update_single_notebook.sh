#!/bin/bash

# usage: update_single_notebook.sh <notebook path> [--links-only]
# exits with one of the codes below if the notebook failed to execute, or if its links failed to update
# if UPDATER_FAILED_NOTEBOOKS_FILE is set, a failed notebook is also appended to it (update_notebooks.sh lists them at the end)

EXIT_INVALID_ARGS=1
EXIT_NO_KERNEL=2
EXIT_COPY_FAILED=3
EXIT_INJECTED_CELLS_FAILED=4
EXIT_EXECUTION_FAILED=5
EXIT_LINKS_UPDATE_FAILED=6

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

# executes the copy, with our cells (see patch_notebook/injected_cells.py) added at its beginning
execute_copy() {
  "$PATCH_DIR/injected_cells.py" add "$copy_path" || return $EXIT_INJECTED_CELLS_FAILED

  if ! time_it "$notebook_label" execute_notebook_inplace "$copy_path"; then
    echo "[!] Not updating $notebook_label, since its execution failed" >&2
    return $EXIT_EXECUTION_FAILED
  fi

  "$PATCH_DIR/injected_cells.py" remove "$copy_path" || return $EXIT_INJECTED_CELLS_FAILED
}

# replaces the notebook with its executed copy, or, in links-only mode, takes only the links from it
update_from_copy() {
  if [[ "$is_links_only" != true ]]; then
    mv "$copy_path" "$notebook_path"
  elif ! "$PATCH_DIR/update_links.py" "$notebook_path" "$copy_path"; then
    echo "[!] Couldn't update the links of $notebook_label. you may update all of its outputs instead (not links-only)" >&2
    return $EXIT_LINKS_UPDATE_FAILED
  fi
}

update_notebook() {
  parse_args "$@" || return $EXIT_INVALID_ARGS
  assert_python3_kernel_exists || return $EXIT_NO_KERNEL
  export_notebook_execution_env

  # we execute a copy, and change the notebook only after the execution succeeded
  # so that an interrupted run (e.g. by ctrl-c) leaves the notebook as it was, and at most a (gitignored) copy next to it
  copy_path="$(copy_notebook "$notebook_path")" || return $EXIT_COPY_FAILED

  execute_copy && update_from_copy
  local status=$?
  rm -f "$copy_path"
  return $status
}

main() {
  update_notebook "$@"
  local status=$?

  if [[ $status -ne 0 && -n "${UPDATER_FAILED_NOTEBOOKS_FILE:-}" ]]; then
    echo "$1" >>"$UPDATER_FAILED_NOTEBOOKS_FILE"
  fi
  exit $status
}

main "$@"
