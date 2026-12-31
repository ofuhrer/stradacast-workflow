# StradaCast workflow

Run a continuous KENDA-CH1 road analysis, launch ICON-CH1-EPS and ICON-CH2-EPS
forecasts from matching checkpoints and browse the results on a local map.
The [standalone core](https://github.com/ofuhrer/stradacast) owns the science.
This client handles acquisition, scheduling, storage and catalogue publication.

**Experimental.** The road analysis is a model estimate. Use these products for
evaluation only. They are unsuitable for directing maintenance or issuing warnings.

## First canton run

Use sibling checkouts of this repository and the
[viewer](https://github.com/ofuhrer/stradacast-frontend). Use Git, uv, Python 3.12,
Rust 1.95, a system linker, Node 26 and npm 11 on macOS or Linux. The lockfile pins
[core 2.3.0](https://github.com/ofuhrer/stradacast/tree/v2.3.0) by commit.
The first sync compiles the Rust extension. See the [Apple Silicon build notes](https://github.com/ofuhrer/stradacast/blob/v2.3.0/docs/guide/development.md#apple-silicon-builds)
if the system linker fails.

From this repository run the following commands.

```sh
uv sync --locked
(cd ../stradacast-frontend && npm ci && npm run build)

uv run --locked stradacast-workflow run --config configs/basel.toml \
  --root .work/bs --canton BS --mode light --hours 3 --history-hours 2

uv run --locked stradacast-workflow status --root .work/bs
uv run --locked stradacast-workflow serve --root .work/bs --port 5180
```

Open [the local viewer](http://127.0.0.1:5180/). The server loads the published feed
automatically. Select the run at bottom left to change between KENDA and the two
forecast systems. The slider shows **valid time**. Select a road to see its series
and the number of valid trajectories. Stop the server with Ctrl-C.

The commands use public OGD assets. First-time network preparation downloads
swisstopo roads and boundaries and can require several GB. The [example](configs/basel.toml)
uses open sky, 100 m spacing and the eligible Basel-Stadt paved network. For a
different canton change both `--canton` and `--root`, e.g. `--canton UR --root .work/ur`.
For terrain or surface horizons change `geography.exposure` to `terrain` or `surface`
in a copy of the TOML and prepare a new root. Raster volume may be substantial.

The viewer checkout supplies the optional `tools/publish.py` bridge. Pass
`--frontend /path/to/stradacast-frontend` to run, watch and serve if it is elsewhere.
The browser reads the same standalone GeoParquet and catalogue formats without this workflow.

## Light and full

| Mode | Hourly KENDA weather | ICON weather members CH1 / CH2 | Road trajectories CH1 / CH2 |
| --- | --- | --- | --- |
| `light` (default) | deterministic | 1 / 1 control | 16 / 16 |
| `full` | deterministic | 11 / 21 including control | 176 / 336 |

By default both modes retain the same 16 physical draws and use the standard two-dimensional
forcing. Light-mode ice fractions represent variation across physical draws given
one weather realization. Full mode includes the meteorological spread. The default
viewer products are summaries. Use a core output profile that retains members when
individual trajectories are required for research.

For [rotating CH2](docs/operations.md#static-preparation-and-rotating-ch2), use full mode with a fresh root. This optional profile computes 84 CH2 paths for summaries while retaining all weather members.

With default sampling, the same root can serve both modes. Replace `--mode light` with `--mode full` in run,
status and serve. Analysis checkpoints and raw control data are shared. Forecast
results and catalogues remain separate. Use a different server port to view both
simultaneously. `--hours` caps each forecast independently. **Omitting this option
requests the full 33 h and 120 h horizons.** The OGD files cover the model grid
even for a single canton. Full runs can be large. Start with a short cap.

## Scheduling and replay

- `run` probes KENDA availability, chooses the latest common initialization for
  the selected models, and requires the complete input set. It reports a missing
  forecast and preserves any successful publication. Add `--models ch1` or
  `--models ch2` to limit the selection.
- `--cycle 2026-12-22T12:00Z` selects an explicit UTC hour. Use a recent cycle
  or a previously cached one. A 15 UTC cycle issues only CH1. An old forecast
  reads the matching checkpoint without rolling back the analysis.
- `--history-hours` sets the initial cold start relative to the first cycle.
  Two hours is a smoke test, not a validated spin-up. Existing histories always
  resume from the last verified hour. An earlier origin requires a new root.
- Run the following in a second terminal alongside the server for continuous
  updates. The default poll interval is 300 seconds. Stop it with Ctrl-C.

```sh
uv run --locked stradacast-workflow watch --config configs/basel.toml \
  --root .work/bs --canton BS --mode light --hours 3
```

Watch advances contiguous hours, then retries eligible CH1 cycles every three
hours and CH2 cycles every six hours in an 18-hour lookback. It waits for missing
analysis forcing and never substitutes a forecast. Only one writer may use a root
at a time. No daemon is installed. There is no automatic retention policy.
Keep enough storage and retain inputs needed for replay beyond OGD availability.

[Storage and recovery](docs/operations.md) · [Architecture](https://github.com/ofuhrer/stradacast/blob/main/docs/guide/system.md)

## Tests

```sh
uv run --locked python -m unittest discover -s tests -v
STRADACAST_CORE=../stradacast STRADACAST_FRONTEND=../stradacast-frontend \
  uv run --locked python -m unittest discover -s tests -v
```

The second command also generates small synthetic GRIB files from the public core
tutorial. It exercises checkpoint restart, unsupported rows, both model products in
both modes, the actual viewer exporter and repeat runs without live data.

Start with a fresh data root when [moving to Balanced v2](docs/operations.md#upgrading-the-core).
