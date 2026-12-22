# Domain and run choices

Keep reusable, public configuration here. The core's TOML describes the network,
forcing, model and output. Refer to a prepared network by version in each run.
See the [2.0 examples](https://github.com/ofuhrer/stradacast/tree/v2.0.0/examples)
for point, regional and national cases. Keep site overrides outside the repository.

Workflow configuration will select model cycles, analysis history, input delivery,
retry rules and retention. Record time in UTC and distinguish weather members from
physical trajectories. Keep model parameters in the core configuration.
