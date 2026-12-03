#!/usr/bin/env python3
"""
usage: update_links.py <notebook to update> <notebook to take the links from>

copies the platform links into the outputs of a notebook, keeping the rest of its outputs as they are
"""

import re
import sys

import nbformat

LINK_PATTERN = re.compile(
    "Quantum program link: https://platform\\.classiq\\.io/circuit/\\S+\\n"
)

# cell index ; output index ; the link itself
Link = tuple[int, int, str]


def main(dest_file: str, source_file: str) -> bool:
    old_nb = nbformat.read(dest_file, as_version=nbformat.NO_CONVERT)
    new_nb = nbformat.read(source_file, as_version=nbformat.NO_CONVERT)

    old_links = extract_links(old_nb.cells)
    new_links = extract_links(new_nb.cells)

    if not validate_links(old_links, new_links):
        return False

    update_links(old_nb.cells, old_links, new_links)
    nbformat.write(old_nb, dest_file)

    print(f"Updated notebook written to: {dest_file}")
    return True


def extract_links(cells: list[dict]) -> list[Link]:
    links = []
    for cell_index, cell in enumerate(cells):
        for output_index, output in enumerate(cell.get("outputs", [])):
            if match := LINK_PATTERN.search(output.get("text", "")):
                links.append((cell_index, output_index, match.group(0)))
    return links


def validate_links(old_links: list[Link], new_links: list[Link]) -> bool:
    if len(old_links) != len(new_links):
        print(
            f"Error: the notebook printed {len(new_links)} links, but its outputs have {len(old_links)}",
            file=sys.stderr,
        )
        return False

    old_cell_indices = [cell_index for cell_index, _, _ in old_links]
    new_cell_indices = [cell_index for cell_index, _, _ in new_links]
    if old_cell_indices != new_cell_indices:
        print(
            "Error: the notebook printed its links in other cells than in its outputs",
            file=sys.stderr,
        )
        return False

    return True


# each old link was found in its output's text, so replacing it always succeeds
def update_links(
    cells: list[dict], old_links: list[Link], new_links: list[Link]
) -> None:
    for (cell_index, output_index, old_link), (_, _, new_link) in zip(
        old_links, new_links
    ):
        output = cells[cell_index]["outputs"][output_index]
        output["text"] = output["text"].replace(old_link, new_link, 1)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(
            f"usage: {sys.argv[0]} <notebook to update> <notebook to take the links from>",
            file=sys.stderr,
        )
        sys.exit(1)

    sys.exit(not main(sys.argv[1], sys.argv[2]))
