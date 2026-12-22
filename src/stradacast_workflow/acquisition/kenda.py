"""Convert one deterministic KENDA hour to the core's native forcing contract."""

from datetime import UTC, datetime

import eccodes as ec
import numpy as np
import xarray as xr
from stradacast.geography import grid_map
from stradacast.grib import FIELDS, GRID, MEANS, SUMS, Request, scan

from .ogd import BUDGETS, ENDPOINTS, HOUR


def mapping(points, constants, epoch, cache):
    """Use the same CH1 horizontal constants and matching rule as ICON."""
    inventory = dict(scan(Request("ch1", epoch, 1, True), constants))
    messages = {k: inventory[k, 0, 0] for k in GRID}
    (grid,) = {m.grid for m in messages.values()}
    (size,) = {m.cells for m in messages.values()}
    cells = grid_map(points, inventory, cache)
    indices = np.unique(cells)
    static = xr.Dataset(coords={"cell": indices}, attrs={"grid": grid, "size": size})
    for k, m in messages.items():
        static[k] = ("cell", m.read(indices))
    return cells, static


def _message(path, static):
    with path.open("rb") as f:
        g = ec.codes_grib_new_from_file(f)
        if g is None:
            raise ValueError(f"Missing KENDA record in {path.name}")
        try:

            def number(key):
                return ec.codes_get_long(g, key)

            if (
                ec.codes_get_message_offset(g) != 0
                or f.tell() != path.stat().st_size
                or number("edition") != 2
                or number("centre") != 215
                or number("generatingProcessIdentifier") != 151
                or ec.codes_get(g, "gridType") != "unstructured_grid"
                or ec.codes_get(g, "uuidOfHGrid") != static.attrs["grid"]
                or number("numberOfDataPoints") != static.attrs["size"]
                or number("numberOfMissing")
                or number("scaleFactorOfFirstFixedSurface") != 0
                or (
                    ec.codes_is_defined(g, "perturbationNumber")
                    and number("perturbationNumber") != 0
                )
            ):
                raise ValueError(
                    f"Invalid KENDA identity, grid or coverage in {path.name}"
                )
            key = tuple(
                number(k)
                for k in (
                    "discipline",
                    "parameterCategory",
                    "parameterNumber",
                    "typeOfFirstFixedSurface",
                    "level",
                )
            )
            name = FIELDS.get(key)
            if name not in ENDPOINTS + BUDGETS:
                raise ValueError(f"Unexpected KENDA parameter {key}")
            support = (
                "instant" if name in ENDPOINTS else "avg" if name in MEANS else "accum"
            )

            def utc(date, time):
                return datetime.strptime(
                    f"{number(date)}{number(time):04d}", "%Y%m%d%H%M"
                ).replace(tzinfo=UTC)

            ref = utc("dataDate", "dataTime")
            valid = utc("validityDate", "validityTime")
            if (
                ec.codes_get(g, "stepType") != support
                or number("startStep") != 0
                or valid != ref + int(name in BUDGETS) * HOUR
            ):
                raise ValueError(f"Wrong time support for {name}")
            err = ec.codes_get_double(g, "packingError")
            values = ec.codes_get_double_elements(
                g, "values", static.cell.values.tolist()
            )
            if not np.isfinite(err) or err < 0 or not np.isfinite(values).all():
                raise ValueError(f"Invalid values for {name}")
            return (valid, name), (values, err)
        finally:
            ec.codes_release(g)


def forcing(paths, static, end):
    start = end - HOUR
    records = dict(_message(p, static) for p in paths)
    required = {(t, k) for t in [start, end] for k in ENDPOINTS} | {
        (end, k) for k in BUDGETS
    }
    if len(records) != len(paths) or records.keys() != required:
        raise ValueError(
            f"Expected two complete KENDA endpoints and one budget ending {end}"
        )
    ds = static.assign_coords(member=[0], hour=[0, 1])
    ds.attrs = dict(model="kenda", cycle=start.isoformat(), grid=static.attrs["grid"])
    fields = {
        k: np.column_stack([records[t, k][0] for t in (start, end)]) for k in ENDPOINTS
    }
    for k in BUDGETS:
        fields[k] = np.column_stack([np.zeros(ds.sizes["cell"]), records[end, k][0]])
    if any((fields[k] <= 0).any() for k in ("PS", "T_2M", "TD_2M", "T_G")) or any(
        (fields[k] < 0).any() for k in BUDGETS
    ):
        raise ValueError("Nonphysical KENDA input")
    residual = fields["TOT_PREC"] - sum(fields[k] for k in SUMS[1:])
    tolerance = 1e-8 + sum(records[end, k][1] for k in SUMS)
    if (residual < -tolerance).any():
        raise ValueError(
            "KENDA precipitation components exceed total beyond packing error"
        )
    fields.update(
        ASOD_S=fields["ASWDIR_S"] + fields["ASWDIFD_S"],
        direct_adjustment=np.zeros_like(residual),
        precipitation_residual=residual,
        unresolved=np.where(residual > tolerance, residual, 0.0),
    )
    # These diagnostics do not drive the column and are absent from this analysis.
    for k in ("SNOWLMT", "VMAX_10M", "VIS"):
        fields[k] = np.full_like(residual, np.nan)
    for name, values in fields.items():
        ds[name] = (("cell", "member", "hour"), values[:, None, :])
    ds.CLCT.attrs["units"] = "%"
    if np.any((ds.CLCT.values < 0) | (ds.CLCT.values > 100)):
        raise ValueError("Cloud cover outside [0,100] percent")
    return ds
