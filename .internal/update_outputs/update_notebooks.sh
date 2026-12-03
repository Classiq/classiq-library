#!/bin/bash

# all this script does is wrap the line:
# 	find . -type f -name "*.ipynb" | xargs -P3 -I{} jupyter nbconvert --to notebook --execute --inplace {}

EXIT_INVALID_CONFIG=1
EXIT_CREATE_BRANCH_FAILED=2
EXIT_UPDATE_PIP_FAILED=3
EXIT_NO_KERNEL=4
EXIT_CREATE_PR_FAILED=5
EXIT_NOTEBOOKS_FAILED=6 # (if the PR failed as well, this is the one returned)

SCRIPT_DIR="$(realpath "$(dirname "$0")")"
source "$SCRIPT_DIR/utils/common.sh"
source "$SCRIPT_DIR/utils/git_utils.sh"
source "$SCRIPT_DIR/utils/jupyter_utils.sh"
source "$SCRIPT_DIR/utils/python_utils.sh"
source "$SCRIPT_DIR/update_notebooks_config.sh" # its options (see --help)

update_notebooks() {
  local links_only_flag
  if [[ "$IS_LINKS_ONLY" == true ]]; then
    links_only_flag="--links-only"
  else
    links_only_flag=""
  fi

  local notebooks
  mapfile -d '' notebooks < <(list_notebooks | sort -zu)
  echo "[*] Updating ${#notebooks[@]} notebook(s)"

  printf '%s\0' "${notebooks[@]}" | xargs -0 -P"$MAX_THREADS" -I{} "$SCRIPT_DIR/update_single_notebook.sh" {} "$links_only_flag"
}

print_failed_notebooks() {
  echo
  echo "[!] Failed to update $(wc -l <"$UPDATER_FAILED_NOTEBOOKS_FILE") notebook(s):"
  sort "$UPDATER_FAILED_NOTEBOOKS_FILE" | sed 's/^/    /'
}

main() {
  local is_valid=true
  parse_args "$@" || is_valid=false

  #
  # 1) Initialization - validations, `git fetch` + create-new-branch, update pip
  #
  print_section "Init"
  cd "$(git rev-parse --show-toplevel)" || exit $EXIT_INVALID_CONFIG
  # validate before making any changes, reporting all the errors at once
  validate_config || is_valid=false
  assert_inside_venv || is_valid=false
  if [[ "$is_valid" != true ]]; then
    exit $EXIT_INVALID_CONFIG
  fi

  # read by `time_it`, both here and in update_single_notebook.sh
  export UPDATER_TRACK_TIME="$SHOULD_TRACK_TIME"

  if [[ "$SHOULD_CREATE_BRANCH" == true ]]; then
    silence_if "$SHOULD_SILENCE_GIT" create_branch_from_main "updating_notebooks_$(date '+%Y.%m.%d_%H.%M')" || exit $EXIT_CREATE_BRANCH_FAILED
  fi
  if [[ "$SHOULD_UPDATE_PIP" == true ]]; then
    time_it "Updating pip" silence_if "$SHOULD_SILENCE_PIP" pip_install_requirements requirements.txt requirements_notebooks.txt || exit $EXIT_UPDATE_PIP_FAILED
  fi
  # once for all the notebooks, and only after pip, which installs jupyter
  assert_python3_kernel_exists || exit $EXIT_NO_KERNEL

  #
  # 2) Update the notebooks
  #
  print_section "Updating notebooks"
  # update_single_notebook.sh adds the notebooks that failed to it. (an interrupted run may leave it in /tmp)
  UPDATER_FAILED_NOTEBOOKS_FILE="$(mktemp)"
  export UPDATER_FAILED_NOTEBOOKS_FILE
  update_notebooks

  #
  # 3) Commit the changes + open PR
  #
  local status=0
  if [[ "$SHOULD_CREATE_PR" == true ]]; then
    print_section "Creating PR"
    # discard the changes to the .synthesis_options.json files
    git restore -- "*.synthesis_options.json"
    if ! commit_files "*.ipynb" "Updating notebooks output" || ! open_pr "Updating output"; then
      status=$EXIT_CREATE_PR_FAILED
    fi
  fi

  #
  # 4) Summary - at the end, since the logs of the notebooks running in parallel are interleaved
  #
  if [[ -s "$UPDATER_FAILED_NOTEBOOKS_FILE" ]]; then
    print_failed_notebooks
    status=$EXIT_NOTEBOOKS_FAILED
  fi
  rm -f "$UPDATER_FAILED_NOTEBOOKS_FILE"
  exit $status
}

main "$@"
