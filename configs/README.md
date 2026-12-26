# Domain and run choices

Start with [basel.toml](basel.toml) for a local, open-sky trial. Use
`--canton` to override its canton or copy the TOML to change sampling,
exposure or road selection. The [core configuration guide](https://github.com/ofuhrer/stradacast/blob/v2.0.0/docs/guide/usage.md)
describes the selection rules. Keep one root per network and use a fresh root
for scientific changes. Paths used by deployed systems stay outside Git.

The workflow controls the weather source, analysis initialization, output paths,
forecast period and member selection. The probabilistic profile provides the
complete state counts and temperature summaries needed by the viewer.

## Uri winter products

Use `configs/uri.toml` with a new data root for a single canton. This requests the
probabilistic profile with physical processes, surface stores, weather, pavement
layers, fluxes and the 10th and 90th percentiles of surface temperature. It uses
the same weather downloads as the short Basel trial. Expect more local storage.
Use the matching viewer publisher with product schema 1. Repeating a cycle upgrades
old catalogues from verified native results when the stored configuration matches.

```sh
uv run --locked stradacast-workflow run --config configs/uri.toml --root .work/uri-winter --mode light --history-hours 6 --hours 24
uv run --locked stradacast-workflow serve --root .work/uri-winter --mode light --port 5181
```

The six hours here initialize the analysis. The viewer can inspect the entire run.
For cold starts the short history and open sky are exploratory assumptions.
