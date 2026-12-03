#!/usr/bin/env python3
"""Keep requirements_notebooks.txt in sync with what the notebooks import.

Adds every third-party package that a notebook imports, directly or through a
local helper module, unless installing requirements.txt installs it already.
Removes the rest. A line with a comment is never removed: use one for a package
that notebooks need without importing it (e.g. an optional dependency of classiq).

Needs requirements.txt installed, which the hook's additional_dependencies do.
"""

import ast
import json
import re
import sys
from importlib import metadata
from pathlib import Path

from _common import PROJECT_ROOT, get_cell_source, iter_files, report

REQUIREMENTS_FILE = PROJECT_ROOT / "requirements_notebooks.txt"
# what users install anyway, with its dependencies, so the notebooks file skips it
BASE_REQUIREMENTS_FILE = PROJECT_ROOT / "requirements.txt"

# import name -> package name, only where they differ
IMPORT_TO_PACKAGE = {
    "sklearn": "scikit-learn",
}

# fallback for cells that IPython syntax (e.g. `?func`) keeps `ast` from parsing
_IMPORT_LINE = re.compile("^\\s*(?:import|from)\\s+(\\w+)", re.MULTILINE)
_PACKAGE_NAME = re.compile("[A-Za-z0-9][A-Za-z0-9._-]*")
_INLINE_COMMENT = re.compile("\\s#")


class Config:
    # if True, the hook does nothing (safety switch)
    IS_DISABLED: bool = False
    # if True, rewrite the requirements file; if False, only report the changes
    SHOULD_AUTO_FIX: bool = True


def main(auto_fix: bool) -> bool:
    _, base = load_requirements(BASE_REQUIREMENTS_FILE)
    installed = installed_by(list(map(_package_of, base)))
    if missing := set(map(_package_of, base)) - installed:
        report(
            _relative(BASE_REQUIREMENTS_FILE),
            f"{sorted(missing)} isn't installed. Run this through pre-commit,"
            " which installs it for the hook",
        )
        return False

    importers = {
        package: path
        for module, path in collect_imports().items()
        if (package := _normalize(IMPORT_TO_PACKAGE.get(module, module)))
        not in installed
    }
    header, requirements = load_requirements(REQUIREMENTS_FILE)

    kept = [
        line
        for line in requirements
        if _package_of(line) in importers or _is_kept_on_purpose(line)
    ]
    removed = sorted(set(map(_package_of, requirements)) - set(map(_package_of, kept)))
    added = sorted(importers.keys() - set(map(_package_of, requirements)))
    if not (added or removed):
        return True

    file = _relative(REQUIREMENTS_FILE)
    for package in added:
        report(
            file,
            f"{'added' if auto_fix else 'missing'} '{package}'"
            f" (imported by {_relative(importers[package])})",
            fixed=auto_fix,
        )
    for package in removed:
        reason = (
            "requirements.txt installs it already"
            if package in installed
            else "no notebook imports it"
        )
        report(
            file,
            f"{'removed' if auto_fix else 'unused'} '{package}': {reason}."
            " If notebooks need it anyway, keep it with a comment saying why",
            fixed=auto_fix,
        )
    if auto_fix:
        dump_requirements(REQUIREMENTS_FILE, header, kept + added)
    return False


#
# Installed packages
#


def installed_by(packages: list[str]) -> set[str]:
    """Return the installed packages among `packages` and their dependencies."""
    installed: set[str] = set()
    todo = list(packages)
    while todo:
        package = todo.pop()
        if package in installed:
            continue
        try:
            requirements = metadata.requires(package) or []
        except metadata.PackageNotFoundError:
            # e.g. a dependency for another platform, which pip skipped
            continue
        installed.add(package)
        todo += [_package_of(line) for line in requirements if not _is_extra(line)]
    return installed


def _is_extra(requirement: str) -> bool:
    # `torch; extra == "qml"` is installed only with `classiq[qml]`
    return "extra" in requirement.partition(";")[2]


#
# Collect imports
#


def collect_imports() -> dict[str, Path]:
    """Map each third-party module to the first file that imports it."""
    stdlib = set(sys.stdlib_module_names)
    importers: dict[str, Path] = {}
    seen: set[Path] = set()
    # a virtualenv inside the repo may ship notebooks of its own
    todo = sorted(iter_files("*.ipynb", exclude_parts=["site-packages"]))
    while todo:
        path = todo.pop(0)
        if path in seen:
            continue
        seen.add(path)
        for source in _code_sources(path):
            for name in sorted(_imported_modules(source)):
                if local := _find_local_module(name, path.parent):
                    todo.extend(local)
                elif name not in stdlib:
                    importers.setdefault(name, path)
    return importers


def _code_sources(path: Path) -> list[str]:
    if path.suffix == ".py":
        return [path.read_text()]

    sources = []
    for cell in json.loads(path.read_text())["cells"]:
        source = get_cell_source(cell)
        if cell["cell_type"] != "code" or source.lstrip().startswith("%%"):
            continue
        # IPython magics and shell commands aren't python
        lines = source.splitlines()
        sources.append("\n".join("" if _is_magic(line) else line for line in lines))
    return sources


def _is_magic(line: str) -> bool:
    return line.lstrip().startswith(("%", "!"))


def _imported_modules(source: str) -> set[str]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set(_IMPORT_LINE.findall(source))

    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module.split(".")[0])
    return modules


def _find_local_module(name: str, directory: Path) -> list[Path]:
    # notebooks import helpers from their own folder or, via sys.path, a parent
    for folder in [directory, *directory.parents]:
        if (module := folder / f"{name}.py").is_file():
            return [module]
        if (package := folder / name).is_dir():
            return sorted(package.rglob("*.py"))
        if folder == PROJECT_ROOT:
            break
    return []


#
# Requirements file I/O
#


def load_requirements(path: Path) -> tuple[list[str], list[str]]:
    """Return the leading comment lines and the requirement lines."""
    header, requirements = [], []
    for line in path.read_text().splitlines():
        if line.startswith("#") and not requirements:
            header.append(line)
        elif line.strip() and not line.startswith("#"):
            requirements.append(line.strip())
    return header, requirements


def dump_requirements(path: Path, header: list[str], requirements: list[str]) -> None:
    separator = [""] if header else []
    lines = header + separator + sorted(requirements, key=_package_of)
    path.write_text("\n".join(lines) + "\n")


def _normalize(name: str) -> str:
    # PEP 503: `qiskit_aer` and `qiskit-aer` are the same package
    return re.sub("[-_.]+", "-", name).lower()


def _package_of(line: str) -> str:
    return _normalize(_PACKAGE_NAME.match(line).group())


def _is_kept_on_purpose(line: str) -> bool:
    return bool(_INLINE_COMMENT.search(line))


def _relative(path: Path) -> str:
    return str(path.relative_to(PROJECT_ROOT))


if __name__ == "__main__":
    if not Config.IS_DISABLED:
        sys.exit(not main(Config.SHOULD_AUTO_FIX))
