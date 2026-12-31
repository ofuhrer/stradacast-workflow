"""Adapt the viewer's optional exporter without depending on it at import time."""

import json
import logging
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from ..acquisition.ogd import HOUR
from ..pipelines.local import save


def entries(feed):
    file = feed / "catalog.json"
    return json.loads(file.read_text())["runs"] if file.exists() else []


def complete(feed, item):
    return all(
        (feed / f).is_file()
        for f in [item["network"], *item["frames"], *item["strips"]]
    )


def publish(job, frontend, mode, when, model=None, run=None):
    """One writer per root. Publish assets first and atomically replace the index."""
    feed = job.root / "published" / mode
    feed.mkdir(parents=True, exist_ok=True)
    runs = entries(feed)
    analysis = model is None
    name = "KENDA-CH1" if analysis else f"ICON-{model.upper()}-EPS"
    previous = [r for r in runs if r["model"] == name]
    if analysis:
        if previous and datetime.fromisoformat(previous[0]["cycle"]) > when:
            return
        run = job.checkpoint(when)
    key = run.relative_to(job.root).as_posix()
    if any(
        r.get("product") == key and r.get("productSchema") == 1 and complete(feed, r)
        for r in previous
    ):
        return
    logging.info("Exporting %s %s", name, when.isoformat())
    with TemporaryDirectory(dir=job.root) as folder:
        stage = Path(folder)
        cmd = [
            sys.executable,
            str(frontend / "tools/publish.py"),
            str(run),
            str(job.network),
            str(stage),
        ]
        if job.ch2_sampling == "rotating-4-v1":
            cmd.extend(
                ["--block", str(job.block), "--workers", str(min(8, job.threads))]
            )
        if analysis:
            cmd.extend(["--analysis", "--source", "MeteoSwiss KENDA-CH1 open data"])
            for n in range(23, 0, -1):
                if when - n * HOUR > job.epoch:
                    cmd.extend(["--earlier", str(job.checkpoint(when - n * HOUR))])
        boundary = job.cfg.cache / "swissboundaries3d_2026-01_2056_5728.gpkg.zip"
        if boundary.exists() and job.cfg.geography.cantons:
            cmd.extend(["--boundaries", str(boundary)])
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        (item,) = entries(stage)
        if item.get("productSchema") != 1:
            raise ValueError("Use a viewer checkout with physical product schema 1")
        if (
            item["networkVersion"] != job.network.name
            or item["model"] != name
            or datetime.fromisoformat(item["cycle"]) != when
            or not complete(stage, item)
        ):
            raise ValueError("Incomplete or mismatched viewer export")
        provenance = item["provenance"]
        rotating = model == "ch2" and job.ch2_sampling == "rotating-4-v1"
        weather = 1 if analysis or mode == "light" else {"ch1": 11, "ch2": 21}[model]
        if (
            provenance["weatherCount"] != weather
            or provenance["physicalCount"] != 16
            or provenance.get("sampling") != ("rotating-4-v1" if rotating else None)
            or provenance.get("drawsPerMember", 16) != (4 if rotating else 16)
            or item["trajectoryCount"] != weather * (4 if rotating else 16)
        ):
            raise ValueError("Viewer export disagrees with forecast sampling")
        item.update(
            product=key,
            mode=mode,
            weatherMembers=weather,
            published=datetime.now(UTC).isoformat(),
            cantons=list(job.cfg.geography.cantons),
        )
        if not analysis:
            description = "control only" if mode == "light" else "all weather members"
            draws = (
                "4 rotating draws from 16 settings" if rotating else "16 physical draws"
            )
            item["source"] = f"{name} {description} × {draws} · " + item["source"]
        for path in stage.glob("*.arrow.bin"):
            path.replace(feed / path.name)
        runs = [
            r
            for r in runs
            if r["model"] != name or (not analysis and r["cycle"] != item["cycle"])
        ]
        runs.append(item)
        runs.sort(key=lambda r: (r["cycle"], r["analysis"], r["model"]), reverse=True)
        save(feed / "catalog.json", {"runs": runs})
