"""Resumable single-network analysis and independent forecast forks."""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gp
from stradacast import Forecast, Result, __version__
from stradacast.exposure import network_manifest
from stradacast.grib import MODELS
from stradacast.ogd import checksum, fetch
from stradacast.storage import current

from ..acquisition import kenda, ogd
from ..acquisition.ogd import HOUR, stamp
from .analysis import advance

log = logging.getLogger(__name__)


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")
    temp.replace(path)


def inputs(paths):
    return {p.name: p.with_suffix(".sha256").read_text().strip() for p in paths}


class Local:
    def __init__(self, root, config, first, history, canton=None):
        self.root = root.resolve()
        self.raw = self.root / "raw"
        self.root.mkdir(exist_ok=True, parents=True)
        self.config = config
        self.options = dict(
            cache=self.root / "static",
            geography=dict(network=self.root / "network"),
            weather=dict(loader="ogd", path=self.raw / "icon", cache=True),
        )
        if canton:
            self.options["geography"]["cantons"] = [canton]
        job = Forecast.from_config(config, **self.options)
        self.cfg = job.config
        if (
            self.cfg.execution.ensemble not in ("balanced", "balanced-v2")
            or self.cfg.physics.mode != "standard"
            or self.cfg.execution.initialization != "cold"
            or self.cfg.execution.epoch is not None
        ):
            raise ValueError(
                "Use standard Balanced physics and leave initialization and epoch to the workflow"
            )
        self.threads = self.cfg.execution.threads or 1
        self.block = self.cfg.output.block_points
        lineage = self.root / "lineage.json"
        plan = self.cfg.model_dump(
            mode="json",
            include={"physics": True, "geography": True},
            exclude={"geography": {"network"}},
        )
        plan["execution"] = self.cfg.execution.model_dump(
            include={"ensemble", "adaptive_snow", "ch2_sampling"}
        )
        # A CH1-only cycle need not be a valid CH2 issue time.
        self.ch2_sampling = job.plan("ch2", first.replace(hour=0)).get("sampling")
        preview = job.plan("ch1", first)
        plan["build_id"] = preview["build_id"]
        if not preview["output"]["viewer_compatible"]:
            raise ValueError(
                "Select road members or probabilistic summaries for the viewer"
            )
        if lineage.exists():
            record = json.loads(lineage.read_text())
            self.epoch = datetime.fromisoformat(record["epoch"])
            self.network = current(self.cfg.geography.network)
            if (
                record["network"] != self.network.name
                or plan != record["plan"]
                or record["core"] != __version__
            ):
                raise ValueError("Analysis lineage changed. Use a fresh data root.")
            network_manifest(self.network)
        else:
            self.epoch = first - history * HOUR
            log.info("Preparing road network")
            self.network = job.prepare()
            save(
                lineage,
                dict(
                    epoch=self.epoch.isoformat(),
                    network=self.network.name,
                    plan=plan,
                    core=__version__,
                ),
            )

        self.driver = job.driver(self.epoch)
        self.points = gp.read_parquet(self.network / "samples.parquet")
        log.info(
            "Network %s: %d of %d supported",
            self.network.name[:12],
            self.points.supported.sum(),
            len(self.points),
        )
        self.history = self.root / "history"
        self._mapping = None

    def checkpoint(self, t):
        return self.history / stamp(t) / "state"

    def latest(self):
        if not self.history.exists():
            return self.epoch
        names = sorted(
            p.parent.name for p in self.history.glob("????????T??Z/inputs.json")
        )
        if not names:
            return self.epoch
        last = datetime.strptime(names[-1], "%Y%m%dT%HZ").replace(tzinfo=UTC)
        if any(
            name != stamp(self.epoch + i * HOUR)
            or not (self.history / name / "state" / "analysis.json").is_file()
            for i, name in enumerate(names, 1)
        ):
            raise ValueError(
                "Gap in stored history. Restore the missing checkpoint before continuing."
            )
        return last

    def checked_state(self, end):
        state = self.checkpoint(end)
        receipt = json.loads((state.parent / "inputs.json").read_text())
        if (
            receipt["network"] != self.network.name
            or receipt["valid"] != end.isoformat()
            or receipt["sha256"] != checksum(state / "analysis.json")
            or json.loads((state / "analysis.json").read_text())["sha256"]
            != checksum(state / "state.npy")
        ):
            raise ValueError(f"Checkpoint changed at {stamp(end)}")
        return state

    def step(self, end):
        previous = None if end - HOUR == self.epoch else self.checked_state(end - HOUR)
        log.info("Acquiring KENDA ending %s", stamp(end))
        files = ogd.kenda(self.raw, end)
        hashes = inputs(files)
        if previous:
            prior = json.loads((previous.parent / "inputs.json").read_text())
            for name in ogd.ENDPOINTS:
                key = f"{stamp(end - HOUR)}-0-{name}.grib2"
                if prior["assets"][key] != hashes[key]:
                    raise ValueError(
                        f"Revised KENDA boundary {key}. Replay in a new root."
                    )
        if self._mapping is None:
            # Horizontal constants are static. Pin one cache key for this entire history.
            grid_key = self.epoch + HOUR * ((-self.epoch.hour) % 6)
            grid = ogd.retry(lambda: fetch(self.raw / "icon", "ch1", grid_key, "GRID"))
            self._mapping = (
                *kenda.mapping(self.points, grid, self.epoch, self.cfg.cache),
                checksum(grid),
            )
        cells, static, grid_digest = self._mapping
        if previous and prior["grid"] != grid_digest:
            raise ValueError("CH1 grid constants changed during analysis")
        native = kenda.forcing(files, static, end)
        self.history.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=self.history) as folder:
            tmp = Path(folder)
            state = advance(
                tmp / "state",
                self.driver,
                end,
                self.points,
                cells,
                native,
                previous,
                self.block,
                self.threads,
            )
            save(
                tmp / "inputs.json",
                dict(
                    assets=hashes,
                    grid=grid_digest,
                    valid=end.isoformat(),
                    network=self.network.name,
                    sha256=checksum(state.path / "analysis.json"),
                    created=datetime.now(UTC).isoformat(),
                ),
            )
            tmp.rename(self.checkpoint(end).parent)
        log.info("Verified history advanced to %s", stamp(end))

    def analyze(self, end):
        if end <= self.epoch:
            raise ValueError(
                "Requested time precedes the first checkpoint. Start a new history in another root."
            )
        t = self.latest()
        while t < end:
            t += HOUR
            self.step(t)
        return self.checked_state(end)

    def forecast(self, model, cycle, mode, hours):
        if mode not in ("light", "full"):
            raise ValueError("Expected light or full")
        state = self.checked_state(cycle)
        n = hours or MODELS[model][2]
        target = self.root / "forecasts" / mode / stamp(cycle) / model / f"{n}h"
        api = Forecast.from_config(
            self.config,
            **self.options,
            execution=dict(
                initialization="analysis",
                analysis=state,
                control=mode == "light",
                hours=n,
            ),
            output=dict(path=target),
        )
        req = api.config.plan(model, cycle)
        expected = api.plan(model, cycle)
        if model == "ch2" and expected.get("sampling") != self.ch2_sampling:
            raise ValueError("Sampling changed during this analysis lineage")
        receipt = target / "inputs.json"
        identity = dict(
            network=self.network.name,
            checkpoint=checksum(state / "analysis.json"),
            core=__version__,
            config=api.config.model_dump(mode="json"),
        )
        if receipt.exists():
            record = json.loads(receipt.read_text())
            if record["identity"] != identity:
                raise ValueError("Changed forecast configuration. Use a new root.")
            result = Result.latest(target)
            if result.path.name != record["run"]:
                raise ValueError("Unexpected forecast pointer")
        else:
            log.info("Acquiring %s %s %s +%dh", model, stamp(cycle), mode, n)
            assets = inputs(ogd.icon(self.raw, req))
            log.info("Computing %s with %d weather member(s)", model, len(req.members))
            result = api.run(model, cycle)
        meta = result.verify()
        if (
            meta["restart_contract"]["engine"] != self.driver.design
            or meta["network_version"] != self.network.name
            or meta["road_trajectories"] != expected["road_trajectories"]
            or meta["expected_members"] != expected["weather_members"]
            or meta["provenance"]["build_id"] != expected["build_id"]
            or meta["provenance"].get("sampling") != expected.get("sampling")
            or meta["initialization"]["restart_sha256"] != checksum(state / "state.npy")
            or meta["initialization"]["method"] != "analysis"
            or meta["model"] != model
            or datetime.fromisoformat(meta["init_time"]) != cycle
        ):
            raise ValueError("Forecast verification mismatch")
        if not receipt.exists():
            save(
                receipt,
                dict(
                    identity=identity,
                    assets=assets,
                    run=result.path.name,
                    created=datetime.now(UTC).isoformat(),
                ),
            )
        log.info(
            "Verified %s %s: %d trajectories",
            model,
            stamp(cycle),
            meta["road_trajectories"],
        )
        return result.path
