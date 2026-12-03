#!/bin/bash

# jupyter helpers for the update_outputs scripts (sourced, not executed)

# environment for executing notebooks unattended
export_notebook_execution_env() {
  # disable popping browser for `show(qprog)` - python's `webbrowser` runs `true <url>`, which does nothing
  export BROWSER=true

  # trigger circuit creation in backend
  export OPENVSCODE="some-dummy-value"
}

assert_python3_kernel_exists() {
  if ! jupyter kernelspec list | tail -n +2 | awk '{print $1}' | grep -xq "python3"; then
    echo "Error: the jupyter kernel 'python3' wasn't found. you may install it with 'python -m ipykernel install --user'" >&2
    return 1
  fi
}

# usage: is_notebook <path>  - jupyter's checkpoints and our copies (see copy_notebook) aren't counted as notebooks
is_notebook() {
  [[ "$1" == *.ipynb && "$1" != *.ipynb_checkpoints/* && "$1" != *.temp.ipynb ]]
}

# usage: find_notebooks <folder> [name pattern, default: *.ipynb]  ->  prints the notebooks, NUL-separated
# skips jupyter's checkpoints and our copies (see copy_notebook)
find_notebooks() {
  find "$1" -name .ipynb_checkpoints -prune -o -type f -name "${2:-*.ipynb}" ! -name "*.temp.ipynb" -print0
}

# usage: copy_notebook <notebook path>  ->  prints the path of the copy (next to the original)
# the copy is gitignored, in case an interrupted run leaves it behind
copy_notebook() {
  local copy_path="$1.temp.ipynb"
  cp "$1" "$copy_path" && echo "$copy_path"
}

# usage: execute_notebook_inplace <notebook path>
# nbconvert runs the kernel in the notebook's folder, so relative paths in the notebook work from anywhere
execute_notebook_inplace() {
  # the kernel's log level silences its "Kernel is running over TCP without encryption" warning
  jupyter nbconvert --to notebook --execute --inplace "$1" \
    --ExecutePreprocessor.kernel_name=python3 \
    '--ExecutePreprocessor.extra_arguments=["--IPKernelApp.log_level=ERROR"]'
}
