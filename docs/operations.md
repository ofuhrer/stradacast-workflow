# Production design

A deployment may serve one canton, a cross-canton road list or the national network.
Give each independent network and scenario its own history and publication namespace.
Use the core to prepare static data once for the chosen selection and terrain configuration.

| Event | Required checks | Durable result |
| --- | --- | --- |
| Static inputs change | Source edition, selection, sampling, masks and compatible state | Pinned network version |
| KENDA-CH1 hour arrives | Previous checkpoint, UTC continuity, all required fields and matching network | New hourly analysis checkpoint |
| ICON-CH1-EPS or ICON-CH2-EPS cycle arrives | Complete selected members, correct grid, matching analysis time and state | Independent forecast run |
| Publication is ready | Checksums, quality masks, matching sample order, metadata and asset availability | Atomic catalogue update |

Run the two forecast systems independently. An incomplete cycle stays pending without
holding up the other model. A missing analysis hour blocks history advancement until
the gap is filled. Resume from the last verified checkpoint. Replaying a forecast
must never rewrite the observed input history or initialize later analyses.

On retries, distinguish exact duplicates from changes in upstream inputs, configuration
or initial state. Preserve previous run references. Record cycle, actual arrival, valid
times, member design, issue time and publication time separately. Store the exact core
revision and input provenance alongside the run.

## First integration test

Use [the synthetic continuous example](https://github.com/ofuhrer/stradacast/blob/v2.0.0/docs/guide/history.md)
before connecting a real feed. Exercise a skipped delivery and a delayed forecast.
Verify no duplicate publication, no gap in the analysis state and a correct fork for
both models at the same hour. Use the viewer's synthetic catalogue for reader checks.
This scenario is the implementation target. Current tests check installed core interfaces.
