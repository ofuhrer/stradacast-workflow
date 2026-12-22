# Domain and run choices

Start with [basel.toml](basel.toml) for a local, open-sky trial. Use
`--canton` to override its canton or copy the TOML to change sampling,
exposure or road selection. The [core configuration guide](https://github.com/ofuhrer/stradacast/blob/v2.0.0/docs/guide/usage.md)
describes the selection rules. Keep one root per network and use a fresh root
for scientific changes. Paths used by deployed systems stay outside Git.

The workflow controls the weather source, analysis initialization, output paths,
forecast period and member selection. The probabilistic profile provides the
complete state counts and temperature summaries needed by the viewer.
