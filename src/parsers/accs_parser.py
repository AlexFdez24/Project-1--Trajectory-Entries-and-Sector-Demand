from pathlib import Path

# ========================================================================================================================================
# Function: parse_accs
# Description: Parses ACC text files, reading non-empty and non-comment lines to extract a list of Area Control Center (ACC) identifiers.
#
# Inputs:
#   file_path : Path to the target ACC file [str | Path].
#
# Outputs:
#   list      : List of extracted ACC names or identifiers [list[str]].
# ========================================================================================================================================
def parse_accs(file_path: str | Path) -> list[str]:
    path = Path(file_path)
    acc_names: list[str] = []

    with path.open(encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                acc_names.append(stripped)

    return acc_names