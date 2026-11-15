import argparse
import pickle
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from src.parsers.accs_parser import parse_accs
from src.parsers.csv_parser import read_capacities_from_csv
from src.parsers.so6_parser import parse_so6
from src.services.airspace_builder import load_airspace
from src.services.demand_calculator import (
    active_intervals_by_sector,
    calculate_demand,
)
from src.services.trajectory_entry_detector import detect_entries

DATA = Path("data")

# ==============================================================================================
# Function: load_entries_and_airspace
# Description: Performs the load entries and airspace operation.
#
# Inputs:
#   min_s                 : Input value [unspecified].
#   reentry_s             : Input value [unspecified].
#   use_cache             : Input value [unspecified].
#
# Outputs:
#   return                : Result or side effects of the operation.
# ==============================================================================================
def load_entries_and_airspace(min_s, reentry_s, use_cache=True):
    airspace = load_airspace(
        are_path=DATA / "sectors_1608.are",
        sls_path=DATA / "sectors_1608.sls",
        spc_path=DATA / "Airspace_1608.spc",
        cfg_path=DATA / "Configuration_1608.cfg",
        cos_path=DATA / "OpeningScheme_1608.cos",
        acc_filter=parse_accs(DATA / "accs.txt"),
    )

    cache = Path(f"output/entries_cache_{min_s}_{reentry_s}.pkl")
    if use_cache and cache.exists():
        print(f"(entradas leidas de la cache {cache})")
        return pickle.loads(cache.read_bytes()), airspace

    trajectories = []
    for so6 in sorted(DATA.glob("*.so6")):
        trajectories.extend(parse_so6(so6))
    print(f"{len(trajectories)} trayectorias; calculando entradas...")
    entries = detect_entries(
        trajectories, airspace,
        minimum_time_seconds=min_s, reentry_time_seconds=reentry_s,
    )
    cache.parent.mkdir(exist_ok=True)
    cache.write_bytes(pickle.dumps(entries))
    return entries, airspace

# ==============================================================================================
# Function: main
# Description: Performs the main operation.
#
# Outputs:
#   return                : Result or side effects of the operation.
# ==============================================================================================
def main():
    p = argparse.ArgumentParser()
    p.add_argument("sector")
    p.add_argument("--window", type=float, default=60, help="minutos")
    p.add_argument("--step", type=float, default=5, help="minutos")
    p.add_argument("--min-time", type=int, default=30, help="segundos")
    p.add_argument("--reentry", type=int, default=60, help="segundos")
    p.add_argument("--date", help="YYYY-MM-DD (por defecto, el dia con mas entradas)")
    p.add_argument("--from", dest="t_from", default="00:00", help="HH:MM")
    p.add_argument("--to", dest="t_to", default="23:59", help="HH:MM")
    p.add_argument("--only-overloads", action="store_true")
    p.add_argument("--no-cache", action="store_true")
    a = p.parse_args()

    entries, airspace = load_entries_and_airspace(a.min_time, a.reentry, not a.no_cache)

    capacities, invalid = read_capacities_from_csv(str(DATA / "capacity_sector_level.csv"))
    cap = {c.sector_name: c.hourly_capacity for c in capacities}

    if a.sector not in cap:
        print(f"\n{a.sector}: sin capacidad valida en el CSV -> se omite del calculo.")
        sys.exit(1)

    mine = sorted((e for e in entries if e.sector_name == a.sector), key=lambda e: e.entry_time)
    if not mine:
        print(f"\n{a.sector}: no tiene entradas.")
        sys.exit(1)

    day_counts = Counter(e.entry_time.date() for e in mine)
    day = datetime.strptime(a.date, "%Y-%m-%d").date() if a.date else day_counts.most_common(1)[0][0]
    h1, m1 = map(int, a.t_from.split(":"))
    h2, m2 = map(int, a.t_to.split(":"))
    t_from = datetime.combine(day, datetime.min.time()).replace(hour=h1, minute=m1)
    t_to = datetime.combine(day, datetime.min.time()).replace(hour=h2, minute=m2)

    print(f"\n=== {a.sector} | dia {day} | {a.t_from}-{a.t_to} | "
          f"ventana {a.window:g} min, step {a.step:g} min ===")
    print(f"Capacidad CSV (horaria): {cap[a.sector]}  ->  capacidad por ventana: "
          f"{cap[a.sector] * a.window / 60:g}")
    print(f"Entradas del sector en total: {len(mine)} (por dia: "
          f"{ {str(d): n for d, n in sorted(day_counts.items())} })")

    shown = [e for e in mine if t_from <= e.entry_time < t_to]
    print(f"\nEntradas entre {a.t_from} y {a.t_to}: {len(shown)}")
    for e in shown[:60]:
        print(f"  {e.entry_time:%H:%M:%S}  ->  {e.exit_time:%H:%M:%S}  "
              f"({e.duration_seconds:.0f} s)  vuelo {e.call_sign}")
    if len(shown) > 60:
        print(f"  ... ({len(shown) - 60} mas)")

    active = active_intervals_by_sector(airspace, {a.sector})
    demands = calculate_demand(
        entries, cap, active, window_minutes=a.window, step_minutes=a.step
    )
    rows = [d for d in demands
            if d.sector_name == a.sector and t_from <= d.window_start < t_to]
    if a.only_overloads:
        rows = [d for d in rows if d.overloaded]

    print(f"\n{'Ventana':<19}{'Demanda':>8}{'Capac.':>8}  Estado   Recuento manual")
    bad = 0
    for d in rows:
        manual = sum(1 for e in mine if d.window_start <= e.entry_time < d.window_end)
        ok = manual == d.demand
        bad += not ok
        state = "OVERLOAD" if d.overloaded else "ok"
        print(f"{d.window_start:%H:%M}-{d.window_end:%H:%M}      "
              f"{d.demand:>8}{d.capacity:>8.1f}  {state:<9}"
              f"{manual}  {'OK' if ok else '<<< NO COINCIDE'}")

    over = sum(d.overloaded for d in rows)
    print(f"\n{len(rows)} ventanas mostradas, {over} en sobrecarga, "
          f"{bad} recuentos manuales que no coinciden.")

    if active.get(a.sector):
        print("\nPeriodos activos del sector ese dia (opening scheme):")
        for s, e in active[a.sector]:
            if s.date() <= day <= e.date():
                print(f"  {s:%Y-%m-%d %H:%M} -> {e:%Y-%m-%d %H:%M}")

if __name__ == "__main__":
    main()