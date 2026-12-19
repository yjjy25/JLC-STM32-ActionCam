"""First-order, battery-only energy and burst-current estimates."""

from dataclasses import asdict, dataclass
from math import isfinite
from typing import Any


@dataclass(frozen=True)
class Budget:
    average_ma: float
    peak_ma: float
    output_w: float
    runtime_h: float
    battery_peak_ma: float
    charge_typ_ma: float
    charge_high_ma: float
    charger_loss_w: float
    state: str
    issues: tuple[str, ...]


def positive(x: Any, name: str) -> float:
    if type(x) not in (int, float) or not isfinite(x) or x <= 0:
        raise ValueError(f"{name} must be finite and positive")
    return float(x)


def evaluate(board: dict, cell_v: float | None = None, extra_peak_ma: float = 0) -> Budget:
    """Report scenario margins. Equipment-specific current limits need bench validation."""
    source, rail = board["cell"], board["rail"]
    v = positive(source["nominal_v"] if cell_v is None else cell_v, "cell voltage")
    nominal = positive(source["nominal_v"], "nominal voltage")
    capacity = positive(source["capacity_mah"], "capacity")
    cutoff = positive(source["stop_v"], "stop threshold")
    full = positive(source["assumed_full_v"], "full voltage")
    if not cutoff < nominal < full or not 2.0 <= v <= full:
        raise ValueError("check 1S voltage range")
    if type(extra_peak_ma) not in (int, float) or not isfinite(extra_peak_ma) or extra_peak_ma < 0:
        raise ValueError("extra peak must be finite and non-negative")
    usable = positive(source["usable_fraction"], "usable fraction")
    avg_eta = positive(rail["average_efficiency"], "average efficiency")
    peak_eta = positive(rail["peak_efficiency"], "peak efficiency")
    if max(usable, avg_eta, peak_eta) > 1:
        raise ValueError("fraction or efficiency exceeds 1")
    out = positive(rail["v"], "rail voltage")
    if not board["loads_ma"]:
        raise ValueError("no loads")
    average = 0.0
    peak = extra_peak_ma
    for name, (normal, burst) in board["loads_ma"].items():
        if positive(normal, name) > positive(burst, name):
            raise ValueError(f"{name} normal current exceeds burst")
        average += normal
        peak += burst
    power = out * average / 1000
    hours = nominal * capacity / 1000 * usable * avg_eta / power
    battery_peak = out * peak / (v * peak_eta)
    r = positive(board["charge"]["iset_ohm"], "ISET")
    if not 590 <= r <= 8900:
        raise ValueError("ISET outside BQ24074 recommended range")
    charge = 1000 * 890 / r
    charge_high = 1000 * 975 / (0.99 * r)
    vin = positive(board["charge"]["vbus_v"], "VBUS")
    if not 4.35 <= vin <= 5.5:
        raise ValueError("expected a 5 V supply")
    issues = []
    if v <= cutoff:
        issues.append("LOW_VOLTAGE")
    if peak > positive(rail["design_peak_ma"], "design peak"):
        issues.append("RAIL_OVERLOAD")
    if battery_peak > positive(source["provisional_peak_ma"], "cell budget"):
        issues.append("CELL_BUDGET")
    if charge_high > positive(source["provisional_charge_ma"], "charge budget"):
        issues.append("CHARGE_BUDGET")
    return Budget(average, peak, power, hours, battery_peak, charge, charge_high,
                  (vin - v) * charge / 1000, "HOLD" if issues else "PASS", tuple(issues))


def report(budget: Budget) -> dict:
    return {key: round(value, 3) if isinstance(value, float) else value
            for key, value in asdict(budget).items()}
