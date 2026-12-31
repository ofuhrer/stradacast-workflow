# StradaCast workflow

Read README.md and docs/operations.md first. Work in this repository's environment.
Use `uv sync --locked` and `uv run --locked python -m unittest discover -s tests -v`.
Pin changes to the public core dependency and regenerate uv.lock intentionally.
Read sibling instructions before making coordinated changes. Keep the core independently usable.

Keep scientific preprocessing, physics, state semantics and product definitions in the core.
Use synthetic examples for tests. Keep deployment secrets, site-specific adapters, hostnames
and runtime data outside this public repository. Never schedule a live job from a test.

## Fast development on main

No forecasters or external users currently depend on a stable interface.
Personal deployment by the maintainer does not change this policy. Revisit it
when the maintainer identifies a forecaster or external consumer who needs stability.

- Land small, tested fixes, improvements and breaking changes on main promptly.
  No deprecation window or major release is required. Remove obsolete interfaces,
  flags, fallbacks and their tests when replacing them. Prefer one current path.
- Keep the workflow, verification and frontend on the latest StradaCast core.
  With each core change, exercise all three against the candidate. At release,
  pin the same tagged commit in both Python lockfiles and refresh the viewer
  exporter, examples and integration tests. Avoid floating dependencies.
  Keep historical verification campaigns pinned to their original builds.
- Update affected clients, tests, examples and documentation together.
  Record breaking changes and how to regenerate affected data. Version changed
  formats and reject incompatible inputs clearly. Preserve tags and research evidence.
- Keep scientific checks, provenance and private data boundaries intact. Merging
  a change does not establish forecast skill or authorize publication or deployment.
