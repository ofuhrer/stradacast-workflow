# StradaCast workflow

Read README.md and docs/operations.md first. Work in this repository's environment.
Use `uv sync --locked` and `uv run --locked python -m unittest discover -s tests -v`.
Pin changes to the public core dependency and regenerate uv.lock intentionally.
Read sibling instructions before making coordinated changes. Keep the core independently usable.

Keep scientific preprocessing, physics, state semantics and product definitions in the core.
Use synthetic examples for tests. Keep deployment secrets, site-specific adapters, hostnames
and runtime data outside this public repository. Never schedule a live job from a test.

## Compatibility during early development

Until the maintainer announces external adoption, breaking changes are acceptable.
Prefer a clean change over a compatibility shim. Update affected clients, examples
and tests together. Document changes to persisted formats, bump affected schema
versions and reject incompatible inputs clearly. Preserve tagged releases and
reproducible evidence. Revisit deprecation policy before onboarding external users.
