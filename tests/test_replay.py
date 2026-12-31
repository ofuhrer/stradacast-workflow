"""Optional offline integration using the public core tutorial's GRIB generator."""

import os
from datetime import UTC, datetime
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

import eccodes as ec
from stradacast.grib import GRID, Request
from stradacast.ogd import checksum

from stradacast_workflow.acquisition import ogd
from stradacast_workflow.pipelines.local import Local
from stradacast_workflow.publication.viewer import entries
from stradacast_workflow.scheduling.cycles import update


@skipUnless(
    os.getenv("STRADACAST_CORE") and os.getenv("STRADACAST_FRONTEND"),
    "Set both checkout paths for offline integration",
)
class Replay(TestCase):
    def test_analysis_and_both_modes(self):
        self.replay(False)

    def test_rotating_forecast(self):
        self.replay(True)

    def replay(self, rotating):
        encode = run_path(
            str(Path(os.environ["STRADACAST_CORE"]) / "examples/synthetic.py")
        )["encode"]
        viewer = Path(os.environ["STRADACAST_FRONTEND"])
        t = datetime(2026, 1, 1, 6, tzinfo=UTC)
        with (
            TemporaryDirectory() as folder,
            patch("stradacast.ogd._lookup", side_effect=AssertionError("No network")),
            patch.object(ogd, "kenda_url", side_effect=AssertionError("No network")),
        ):
            root = Path(folder)
            config = root / "test.toml"
            config.write_text("""[geography]
exposure="open"
points=[{id="A", lon=9.45, lat=47.1, elevation=480}, {id="B", lon=9.45,lat=47.1,elevation=470,structure="tunnel"}, {id="C",lon=9.46,lat=47.11,elevation=480}]
[execution]
threads=1
[output]
profile="probabilistic"
""")

            if rotating:
                from stradacast_workflow.cli import main

                config.write_text(
                    config.read_text().replace(
                        "threads=1", 'threads=2\nch2_sampling="rotating-4-v1"'
                    )
                    + 'products="summaries"\ncheckpoint=false\ninterval_minutes=60\nstatistics=["mean"]\nquantiles=[]\n'
                )
                self.assertEqual(
                    main(
                        [
                            "prepare",
                            "--root",
                            folder,
                            "--config",
                            str(config),
                            "--cycle",
                            t.isoformat(),
                        ]
                    ),
                    0,
                )
                self.assertFalse((root / "raw").exists())
                self.assertFalse((root / "published").exists())

            def put(directory, name, data):
                p = root / "raw" / directory / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
                p.with_suffix(".sha256").write_text(checksum(p))

            for offset in range(3):
                start = t - (2 - offset) * ogd.HOUR
                for name in ogd.ENDPOINTS + (ogd.BUDGETS if offset < 2 else ()):
                    lead = int(name in ogd.BUDGETS)
                    g = ec.codes_new_from_message(
                        encode(name, lead, 0, hour=start.hour)
                    )
                    try:
                        ec.codes_set(g, "generatingProcessIdentifier", 151)
                        put(
                            "kenda",
                            f"{ogd.stamp(start)}-{lead}-{name}.grib2",
                            ec.codes_get_message(g),
                        )
                    finally:
                        ec.codes_release(g)
            for m in ("ch1", "ch2"):
                request = Request(m, t, 1)
                for name, lead, eps in ogd.icon_specs(request):
                    data = (
                        b"".join(encode(f, 0, 0, m) for f in GRID)
                        if name == "GRID"
                        else b"".join(
                            encode(name, lead, k, m, hour=t.hour)
                            for k in request.members
                            if bool(k) == eps
                        )
                    )
                    put(
                        "icon",
                        f"{m}-{t:%Y%m%d%H%M%S}-{lead}-{name}-{'eps' if eps else 'ctrl'}.grib2",
                        data,
                    )
            job = Local(root, config, t, 2)
            self.assertEqual(job.driver.design, "column-3/balanced-2/adaptive-snow-2")
            job.analyze(t - ogd.HOUR)
            first = checksum(job.checkpoint(t - ogd.HOUR) / "state.npy")
            cases = (
                [("full", [16, 84, 176])]
                if rotating
                else [("light", [16, 16, 16]), ("full", [16, 176, 336])]
            )
            for mode, counts in cases:
                update(
                    Local(root, config, t, 2), viewer, mode, t, ["ch1", "ch2"], 1, False
                )
                feed = root / "published" / mode
                records = entries(feed)
                self.assertEqual(sorted(r["trajectoryCount"] for r in records), counts)
                self.assertEqual(len(records[0]["times"]), 2)
                for record in records:
                    info = record["provenance"]
                    if not record["analysis"]:
                        self.assertEqual(info["packageVersion"], "2.3.0")
                        self.assertEqual(len(info["buildId"]), 64)
                    if rotating and record["model"] == "ICON-CH2-EPS":
                        self.assertEqual(info["sampling"], "rotating-4-v1")
                        self.assertEqual(info["physicalCount"], 16)
                        self.assertEqual(info["drawsPerMember"], 4)
                        self.assertEqual(record["weatherMembers"], 21)
                        self.assertIn("4 rotating", record["source"])
                    self.assertEqual(
                        info.get("drawsPerMember", info["physicalCount"])
                        * info["weatherCount"],
                        record["trajectoryCount"],
                    )
                    self.assertEqual(
                        info["engine"],
                        job.driver.analysis_version
                        if record["analysis"]
                        else job.driver.design,
                    )
                update(job, viewer, mode, t, ["ch1", "ch2"], 1, False)
                self.assertEqual(entries(feed), records)
                self.assertEqual(
                    checksum(job.checkpoint(t - ogd.HOUR) / "state.npy"), first
                )
            if rotating:
                other = root / "full.toml"
                other.write_text(
                    config.read_text().replace(
                        'ch2_sampling="rotating-4-v1"', 'ch2_sampling="full"'
                    )
                )
                with self.assertRaisesRegex(ValueError, "lineage"):
                    Local(root, other, t, 2)
                return
            for changed in ['ensemble="balanced"', "adaptive_snow=false"]:
                other = root / "changed.toml"
                other.write_text(
                    config.read_text().replace("threads=1", "threads=1\n" + changed)
                )
                with self.assertRaisesRegex(ValueError, "lineage"):
                    Local(root, other, t, 2)
