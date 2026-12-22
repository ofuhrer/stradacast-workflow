# StradaCast workflow

Deployment-specific Python client for [StradaCast](https://github.com/ofuhrer/stradacast).
It will maintain KENDA-CH1 analysis history, run ICON-CH1-EPS and ICON-CH2-EPS cycles
when available, and publish products to the [viewer](https://github.com/ofuhrer/stradacast-frontend).

**Initial scaffold.** The package, core dependency and interface checks are in place.
Live ingestion, scheduling, retries and publication are planned. No services are started.
For a single forecast, install [the core alone](https://github.com/ofuhrer/stradacast/tree/v2.0.0).
The core owns terrain preparation, state advancement, forecast physics and product definitions.

[System architecture](https://github.com/ofuhrer/stradacast/blob/7b86e5d0fb535a7e008dd82faf460a7b7b5c1014/docs/guide/system.md) · [Operations](docs/operations.md) · [Configurations](configs/README.md) · [Deployments](deployments/README.md)

## Installation and checks

Use CPython 3.12, uv, Git, Rust 1.95 and a system linker. The lockfile pins
the source commit for [core v2.0.0](https://github.com/ofuhrer/stradacast/tree/v2.0.0).
The first sync downloads dependencies and builds the Rust extension.
No sibling checkout or private credential is required for the core dependency.

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
```

For Apple Silicon linker issues see the [core build notes](https://github.com/ofuhrer/stradacast/blob/v2.0.0/docs/guide/development.md#apple-silicon-builds).

## Package layout

| Area under `src/stradacast_workflow/` | Intended responsibility |
| --- | --- |
| `acquisition/` | Check cycle availability and normalize authorized ICON and KENDA inputs. |
| `pipelines/` | Coordinate analysis, forecast and backfill jobs through the public core API. |
| `publication/` | Publish immutable products and atomically update the operational catalogue. |
| `scheduling/` | Translate delivery events and scheduled checks into pipeline requests. |
| `monitoring/` | Track freshness, missing hours, processing failures and recovery. |

These checks cover software interfaces only. The forecasts are experimental.
