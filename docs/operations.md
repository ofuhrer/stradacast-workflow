# Storage and recovery

Use one data root per network and history epoch. This deployment uses the
[MeteoSwiss KENDA catalogue](https://opendatadocs.meteoswiss.ch/e-forecast-data/e5-numerical-weather-analysis-data)
and the core's exact-cycle ICON OGD loader.

| Directory | Contents |
| --- | --- |
| `static/`, `network/` | swisstopo caches, cell mappings, prepared network and its current pointer |
| `lineage.json` | UTC origin, pinned network, physics and core version |
| `raw/kenda/`, `raw/icon/` | Cached public GRIB2 and checksums |
| `history/<hour>/` | Analysis checkpoint, grid and forcing provenance |
| `forecasts/<mode>/<cycle>/<model>/<horizon>/` | Original verified result and acquisition receipt |
| `published/<mode>/` | Atomic catalogue and binary Arrow geometry, frames and histories |

The local server exposes only the viewer build and the selected catalogue and Arrow
assets. Keep native manifests on the processing machine. They contain local paths.

## Input and run identity

Each analysis hour requires PS, T_2M, TD_2M, U_10M, V_10M, T_G and CLCT at both
endpoints, plus ASWDIR_S, ASWDIFD_S, ATHD_S, TOT_PREC, RAIN_GSP, SNOW_GSP and
GRAU_GSP for the hour starting at the left endpoint. The CH1 horizontal constants
are used only after a grid identity check. Preserve GRIB validity, packing tolerance,
the shared endpoint, support masks and absolute row order across restarts.

Each ICON fork uses the checkpoint valid at the cycle, even after delayed delivery.
The native manifest records its restart hash. Check the state, network, model, cycle
and trajectory count before publishing. Forecasts never write analysis state.
Switching mode keeps the history unchanged. Repeating a completed run verifies and
reuses the result. A different horizon gets its own native directory. The catalogue
shows the most recently published horizon for each model and cycle. The analysis
entry exposes up to 24 contiguous hours. Old assets remain available to open readers.

## Failure handling

- An absent or incomplete hour stops analysis advancement. Retry with the same root
  when available. If an interval has aged out, restore its cached GRIBs and checksums
  or initialize a new root. Do not join non-contiguous states.
- A missing forecast leaves other models eligible. The one-shot command exits
  unsuccessfully for pending runs. Repeat it or use watch. Replay an older issue
  explicitly if outside the automatic retry window.
- A changed network, physics, boundary or corrupted checkpoint requires investigation.
  Restore a known complete version or replay from a fresh root. Never edit a digest
  to make an altered file pass validation.
- The publisher stages output before replacing the catalogue. If publication fails,
  retain the native result, repair the exporter and repeat. Readers see the previous
  complete catalogue. Keep old assets until all clients have stopped using them.
- Static caches and model results can grow considerably. There is no background
  cleanup. Place the root on a sufficiently large volume and monitor it.

## Upgrading the core

The workflow pins StradaCast 2.3.0. Use a fresh data root when upgrading.
Rebuild the hourly analysis from the original inputs. Keep earlier histories
with the code that produced them. The default is Balanced v2 with adaptive
snow forecasts and a fine snow timestep in the deterministic analysis.

The workflow derives both drivers from the same plan. Changing the network,
ensemble, forecast clock or build requires a fresh root. The viewer needs
surface temperature and state for all paths or compatible probability summaries.
Compact pavement output alone cannot supply these fields.

When updating the pin, change the source commit in pyproject.toml, run
`uv lock` and `uv sync --locked`, and run the [offline replay](../README.md)
with the matching core and frontend checkouts. Check that both forecast systems
publish the expected build and analysis design before using a new root.

## Static preparation and rotating CH2

Use the matching 2.3.0 core and viewer for per-road plans and rotating CH2.
With a new root, `stradacast-workflow prepare --root ROOT --config CONFIG --cycle CYCLE --history-hours HOURS`
sets the initial epoch and prepares the static network. It can acquire missing
geodata. It leaves weather, history and feeds untouched. Use the same root,
core build and config for subsequent issues. A new plan or sampling design
requires a fresh root and history.

For `execution.ch2_sampling = "rotating-4-v1"`, select Balanced v2, hourly
probabilistic summaries and `checkpoint = false` for forecasts. Use
`--mode full` to include every weather member. KENDA retains 16 histories,
CH1 retains 176 trajectories and CH2 uses four rotating settings for each
of 21 members. Request one system per timed invocation using `--models ch2`
or `--models ch1`. The viewer exporter uses up to eight concurrent writers
for this profile. Run times include verification and catalogue creation.
Measure browser readiness separately.
