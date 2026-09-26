"""Parser for the accs.txt file.

The file contains one ACC (Area Control Centre) name per line.
Blank lines and lines starting with '#' are ignored.

Example
-------
LEBLTMA
LECBCTAE
LECBCTAW
...
"""

from __future__ import annotations

from pathlib import Path


def parse_accs(file_path: str | Path) -> list[str]:
    """Read *file_path* and return a list of ACC names.

    Parameters
    ----------
    file_path:
        Path to the accs.txt file.

    Returns
    -------
    list[str]
        ACC names in file order, stripped of surrounding whitespace.
        Blank lines and comment lines (starting with '#') are skipped.
    """
    path = Path(file_path)
    acc_names: list[str] = []

    with path.open(encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                acc_names.append(stripped)

    return acc_names
