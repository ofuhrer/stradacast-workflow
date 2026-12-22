"""UTC cycle selection and a bounded retry window for late ICON deliveries."""

import logging
from datetime import UTC

from stradacast.grib import MODELS
from stradacast.ogd import AcquisitionError

from ..acquisition.ogd import HOUR, kenda_url, stamp
from ..publication.viewer import publish

CADENCE = {"ch1": 3, "ch2": 6}


def due(t, models):
    return [m for m in models if t.hour % CADENCE[m] == 0]


def available(now):
    # The catalogue has no atomic marker for an hour. Probe cheap metadata first,
    # then require every field before actually advancing the history.
    hour = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    for i in range(12):
        end = hour - i * HOUR
        try:
            kenda_url(end, "PS", 0)
            kenda_url(end - HOUR, "TOT_PREC", 1)
            return end
        except AcquisitionError:
            continue
    raise AcquisitionError("No recent KENDA hour found. Check OGD availability.")


def latest_cycle(t, models):
    return t - (t.hour % max(CADENCE[m] for m in models)) * HOUR


def dispatch(job, frontend, mode, cycles, models, hours):
    """Each failed forecast remains retryable without suppressing other cycles."""
    failures = []
    for cycle in cycles:
        for model in due(cycle, models):
            try:
                run = job.forecast(
                    model, cycle, mode, min(hours or MODELS[model][2], MODELS[model][2])
                )
                publish(job, frontend, mode, cycle, model, run)
            except Exception as exc:
                logging.error("%s %s pending: %s", model, stamp(cycle), exc)
                failures.append((model, cycle))
    return failures


def update(job, frontend, mode, end, models, hours, continuous):
    try:
        job.analyze(end)
    except AcquisitionError as exc:
        if not continuous:
            raise
        logging.warning("History paused: %s", exc)
    last = job.latest() if continuous else end
    if last <= job.epoch:
        raise AcquisitionError("Waiting for the first complete KENDA interval")
    publish(job, frontend, mode, last)
    if continuous:
        # Retry recent cycles newest first, always using the exact matching state.
        cycles = [last - i * HOUR for i in range(18) if last - i * HOUR > job.epoch]
    else:
        cycles = [last]
    failures = dispatch(job, frontend, mode, cycles, models, hours)
    if failures:
        raise AcquisitionError(f"{len(failures)} forecasts pending. Rerun to retry.")
