import time
from pathlib import Path

from src.services.airspace_builder import load_airspace
from src.parsers.accs_parser import parse_accs
from src.parsers.so6_parser import parse_so6
from src.services.trajectory_entry_detector import detect_entries
from src.services.entry_exporter import export_entries_csv


DATA_DIR = Path("data")
OUTPUT = Path("output/entry_results.csv")


t_total = time.perf_counter()


# ============================================================
# 1. LOAD AIRSPACE
# ============================================================

t0 = time.perf_counter()

acc_filter = parse_accs(DATA_DIR / "accs.txt")

airspace = load_airspace(
    are_path=DATA_DIR / "sectors_1608.are",
    sls_path=DATA_DIR / "sectors_1608.sls",
    spc_path=DATA_DIR / "Airspace_1608.spc",
    cfg_path=DATA_DIR / "Configuration_1608.cfg",
    cos_path=DATA_DIR / "OpeningScheme_1608.cos",
    acc_filter=acc_filter,
)

print(f"Airspace cargado en {time.perf_counter() - t0:.1f} s")


# ============================================================
# 2. LOAD ALL SO6 FILES
# ============================================================

t0 = time.perf_counter()

trajectories = []

so6_files = sorted(DATA_DIR.glob("*.so6"))

for so6_file in so6_files:
    print(f"Leyendo {so6_file.name}...")
    trajectories.extend(parse_so6(so6_file))

print(
    f"{len(trajectories)} trayectorias cargadas "
    f"desde {len(so6_files)} archivo(s) "
    f"en {time.perf_counter() - t0:.1f} s"
)


# ============================================================
# 3. SECTORS
# ============================================================

used_sectors = set()

for config in airspace.configurations.values():
    used_sectors.update(config.sector_names)

print(
    f"Sectores utilizados: {len(used_sectors)}, "
    f"Trayectorias: {len(trajectories)}"
)


# ============================================================
# 4. DETECT ENTRIES
# ============================================================

t0 = time.perf_counter()

entries = detect_entries(
    trajectories,
    airspace,
    minimum_time_seconds=30,
    reentry_time_seconds=60,
)

print(
    f"{len(entries)} entradas calculadas "
    f"en {time.perf_counter() - t0:.1f} s"
)


# ============================================================
# 5. EXPORT CSV
# ============================================================

OUTPUT.parent.mkdir(parents=True, exist_ok=True)

t0 = time.perf_counter()

export_entries_csv(entries, OUTPUT)

print(
    f"CSV guardado en {OUTPUT} "
    f"en {time.perf_counter() - t0:.1f} s"
)


print(
    f"\nTiempo total: "
    f"{time.perf_counter() - t_total:.1f} segundos"
)