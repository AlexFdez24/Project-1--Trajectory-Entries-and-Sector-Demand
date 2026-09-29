from pathlib import Path


def parse_accs(file_path: str | Path) -> list[str]:
    path = Path(file_path)
    acc_names: list[str] = []

    with path.open(encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                acc_names.append(stripped)

    return acc_names
