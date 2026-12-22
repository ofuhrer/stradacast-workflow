import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from stradacast.grib import Request
from stradacast.ogd import AcquisitionError

from stradacast_workflow.acquisition import ogd
from stradacast_workflow.cli import cycle
from stradacast_workflow.pipelines.local import Local
from stradacast_workflow.publication.viewer import publish
from stradacast_workflow.scheduling.cycles import dispatch, due, latest_cycle

T = datetime(2026, 1, 1, 12, tzinfo=UTC)


class Schedules(TestCase):
    def test_light_and_full_assets(self):
        for m, n in [("ch1", 11), ("ch2", 21)]:
            light = Request(m, T, 2, True)
            full = Request(m, T, 2, False)
            self.assertEqual(list(light.members), [0])
            self.assertEqual(len(full.members), n)
            specs = list(ogd.icon_specs(full))
            self.assertEqual(len(specs), 1 + 2 * 18 * 2)
            self.assertEqual(
                [s for s in specs if not s[-1]], list(ogd.icon_specs(light))
            )
            self.assertNotIn(("GRID", 0, True), specs)

    def test_leads_and_independence(self):
        self.assertEqual(due(T + ogd.HOUR, ["ch1", "ch2"]), [])
        self.assertEqual(due(T + 3 * ogd.HOUR, ["ch1", "ch2"]), ["ch1"])
        self.assertEqual(latest_cycle(T + 5 * ogd.HOUR, ["ch1", "ch2"]), T)
        job = Mock()
        job.forecast.side_effect = [AcquisitionError("late"), Path("ch2")]
        with (
            patch("stradacast_workflow.scheduling.cycles.publish") as output,
            self.assertLogs(level="ERROR"),
        ):
            failures = dispatch(job, Path("."), "full", [T], ["ch1", "ch2"], None)
        self.assertEqual(failures, [("ch1", T)])
        output.assert_called_once_with(job, Path("."), "full", T, "ch2", Path("ch2"))
        self.assertEqual([c.args[-1] for c in job.forecast.call_args_list], [33, 120])

    def test_explicit_utc(self):
        self.assertEqual(cycle("2026-01-01T12:00Z"), T)
        from argparse import ArgumentTypeError

        for t in ["2026-01-01T12:01Z", "2026-01-01T12:00", "2026-01-01T12:00+01:00"]:
            with self.assertRaises(ArgumentTypeError):
                cycle(t)

    def test_analysis_gap(self):
        job = Local.__new__(Local)
        job.epoch = T
        with TemporaryDirectory() as temp:
            job.history = Path(temp)
            for i in (1, 3):
                p = job.history / ogd.stamp(T + i * ogd.HOUR)
                p.mkdir()
                (p / "inputs.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "Gap"):
                job.latest()

    def test_analysis_budgets_are_preceding_hour(self):
        calls = []

        def record(_, t, field, h):
            calls.append((t, field, h))

        with patch.object(ogd, "kenda_asset", record):
            ogd.kenda(Path("."), T)
        self.assertEqual(len(calls), 21)
        self.assertEqual(
            {c for c in calls if c[2] == 1}, {(T - ogd.HOUR, k, 1) for k in ogd.BUDGETS}
        )
        self.assertIn((T, "CLCT", 0), calls)

    def test_bad_cache_rejected(self):
        with TemporaryDirectory() as d:
            f = Path(d) / (ogd.stamp(T) + "-0-PS.grib2")
            f.write_bytes(b"GRIB7777")
            f.with_suffix(".sha256").write_text("corrupt")
            with self.assertRaisesRegex(AcquisitionError, "Damaged"):
                ogd.kenda_asset(Path(d), T, "PS", 0)

    def test_no_catalogue_change_on_export_failure(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            job = Mock(root=root, network=root / "network")
            job.cfg.cache = root
            target = root / "published/light/catalog.json"
            target.parent.mkdir(parents=True)
            old = json.dumps(dict(runs=[]))
            target.write_text(old)
            with (
                patch("subprocess.run", side_effect=RuntimeError("interrupted")),
                self.assertRaises(RuntimeError),
            ):
                publish(job, root, "light", T, "ch1", root / "run")
            self.assertEqual(target.read_text(), old)

    def test_probe_missing_budget_and_cross_midnight(self):
        from stradacast_workflow.scheduling import cycles

        midnight = T + 12 * ogd.HOUR
        with patch.object(
            cycles,
            "kenda_url",
            side_effect=["asset", AcquisitionError("late"), "asset", "asset"],
        ):
            self.assertEqual(cycles.available(midnight), midnight - ogd.HOUR)
        self.assertEqual(
            cycles.latest_cycle(midnight - ogd.HOUR, ["ch1", "ch2"]), T + 6 * ogd.HOUR
        )

    def test_delayed_analysis_still_allows_older_forks(self):
        from stradacast_workflow.scheduling import cycles

        job = Mock(epoch=T - 2 * ogd.HOUR)
        job.analyze.side_effect = AcquisitionError("missing new hour")
        job.latest.return_value = T
        with patch.object(cycles, "publish"), self.assertLogs(level="WARNING"):
            cycles.update(
                job, Path("."), "light", T + 3 * ogd.HOUR, ["ch1", "ch2"], 3, True
            )
        self.assertEqual(
            [c.args for c in job.forecast.call_args_list],
            [("ch1", T, "light", 3), ("ch2", T, "light", 3)],
        )

    def test_changed_checkpoint_is_not_reused(self):
        from stradacast.ogd import checksum

        with TemporaryDirectory() as d:
            job = Local.__new__(Local)
            job.history = Path(d)
            job.network = Path("version")
            state = job.checkpoint(T)
            state.mkdir(parents=True)
            (state / "state.npy").write_bytes(b"old")
            (state / "analysis.json").write_text(
                json.dumps(dict(sha256=checksum(state / "state.npy")))
            )
            (state.parent / "inputs.json").write_text(
                json.dumps(
                    dict(
                        network="version",
                        valid=T.isoformat(),
                        sha256=checksum(state / "analysis.json"),
                    )
                )
            )
            self.assertEqual(job.checked_state(T), state)
            (state / "state.npy").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Checkpoint changed"):
                job.checked_state(T)

    def test_mismatched_catalogue_field(self):
        from io import BytesIO

        wrong = {
            "collection": ogd.KENDA,
            "assets": {"field": {"href": "https://example.org/grib"}},
            "properties": {"forecast:variable": "T_G"},
        }
        with patch.object(
            ogd,
            "_request",
            return_value=BytesIO(json.dumps({"features": [wrong]}).encode()),
        ):
            with self.assertRaisesRegex(
                AcquisitionError, "Unexpected catalogue record"
            ):
                ogd.kenda_url(T, "PS", 0)
