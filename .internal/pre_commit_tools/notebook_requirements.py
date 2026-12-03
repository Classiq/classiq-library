#!/usr/bin/env python3
"""Keep requirements_notebooks.txt in sync with what the notebooks import.

Lists every third-party package that a notebook imports, directly or through a
local helper module, unless requirements.txt installs it already. A line with a
comment is always kept: use one for a package that notebooks need without
importing it (e.g. an optional dependency of classiq).

Run it through pre-commit: its environment has only requirements.txt installed.
"""

import json
import re
import sys
from importlib import metadata
from pathlib import Path

from _common import PROJECT_ROOT, get_cell_source, iter_files, report

FILE_NAME = "requirements_notebooks.txt"
REQUIREMENTS_FILE = PROJECT_ROOT / FILE_NAME

# import name -> package name, only where they differ
IMPORT_TO_PACKAGE = {
    "sklearn": "scikit-learn",
}

_IMPORT = re.compile("^ *(?:from|import) +(\\w+)", re.MULTILINE)
_PACKAGE_NAME = re.compile("[\\w.-]+")


class Config:
    # if True, the hook does nothing (safety switch)
    IS_DISABLED: bool = False
    # if True, rewrite the requirements file; if False, only report it
    SHOULD_AUTO_FIX: bool = True


def main(auto_fix: bool) -> bool:
    header, lines = load_requirements()
    listed = {_package_of(line): line for line in lines}

    # imported on top of requirements.txt, or kept on purpose with a comment
    commented = {package for package, line in listed.items() if " #" in line}
    needed = (imported_packages() - installed_packages()) | commented

    missing = needed - listed.keys()
    unneeded = listed.keys() - needed

    for package in sorted(missing):
        report(FILE_NAME, f"missing '{package}': a notebook imports it", fixed=auto_fix)
    for package in sorted(unneeded):
        report(
            FILE_NAME, f"unneeded '{package}'. To keep it, comment why", fixed=auto_fix
        )

    if auto_fix:
        # a listed package keeps its line, with its version and comment
        lines = [listed.get(package, package) for package in sorted(needed)]
        dump_requirements(header, lines)
    return not (missing or unneeded)


def installed_packages() -> set[str]:
    # pre-commit installs requirements.txt in the hook's environment
    return {_normalize(dist.name) for dist in metadata.distributions()}


def imported_packages() -> set[str]:
    modules = imported_modules() - set(sys.stdlib_module_names)
    return {_normalize(IMPORT_TO_PACKAGE.get(module, module)) for module in modules}


#
# Imports
#


def imported_modules() -> set[str]:
    """Modules that notebooks import, following imports of local helper modules."""
    files = iter_files("*.ipynb", exclude_parts=["site-packages"])
    modules = set()
    for path in files:  # `files` grows as helpers are found
        for module in _IMPORT.findall(_code(path)):
            if helpers := _local_module(module, path.parent):
                files += [helper for helper in helpers if helper not in files]
            else:
                modules.add(module)
    return modules


def _code(path: Path) -> str:
    if path.suffix == ".py":
        return path.read_text()
    elif path.suffix == ".ipynb":
        cells = json.loads(path.read_text())["cells"]
        return "\n".join(
            get_cell_source(cell) for cell in cells if cell["cell_type"] == "code"
        )
    else:
        raise ValueError(f"Expected a .py or .ipynb file, got {path}")


def _local_module(name: str, folder: Path) -> list[Path]:
    # next to the notebook, or above it (some notebooks add `..` to sys.path)
    while folder != PROJECT_ROOT.parent:
        if (file := folder / f"{name}.py").is_file():
            return [file]
        if (package := folder / name).is_dir():
            return list(package.rglob("*.py"))
        folder = folder.parent
    return []


#
# Requirements file
#


def load_requirements() -> tuple[str, list[str]]:
    """Return the header comment and the requirement lines."""
    header, _, body = REQUIREMENTS_FILE.read_text().partition("\n\n")
    return header, [line for line in body.splitlines() if line.strip()]


def dump_requirements(header: str, lines: list[str]) -> None:
    REQUIREMENTS_FILE.write_text("\n".join([header, "", *lines]) + "\n")


def _package_of(line: str) -> str:
    return _normalize(_PACKAGE_NAME.match(line).group())


def _normalize(name: str) -> str:
    # PEP 503: `qiskit_aer` and `qiskit-aer` are the same package
    return re.sub("[-_.]+", "-", name).lower()


if __name__ == "__main__":
    if not Config.IS_DISABLED:
        sys.exit(not main(Config.SHOULD_AUTO_FIX))
