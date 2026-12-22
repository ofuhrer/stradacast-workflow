# Deployment boundary

A deployment supplies the runner, credentials, paths, storage quotas and notifications.
Keep internal adapters, actual service endpoints and secrets in the deployment environment.
Use small public or synthetic datasets for development.

Keep raw inputs, static network versions, hourly checkpoints, full runs and publication
assets in separate storage locations. Only the publication directory is web-facing.
A failed run must leave the last successful catalogue readable. A retention job must
respect pinned checkpoints and published assets. No scheduler is installed by this scaffold.
