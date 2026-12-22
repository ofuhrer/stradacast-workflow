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
