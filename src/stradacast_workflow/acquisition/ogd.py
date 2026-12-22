"""Exact-cycle OGD acquisition. Signed URLs never enter persistent metadata."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from stradacast.grib import MEANS, SUMS, Request
from stradacast.ogd import ROOT, AcquisitionError, _request, checksum, fetch

HOUR = timedelta(hours=1)
ENDPOINTS = ("PS", "T_2M", "TD_2M", "U_10M", "V_10M", "T_G", "CLCT")
BUDGETS = MEANS[1:] + SUMS
KENDA = "ch.meteoschweiz.ogd-analysis-kenda-ch1"


def stamp(t):
    return t.strftime("%Y%m%dT%HZ")


def retry(operation):
    for attempt in range(3):
        try:
            return operation()
        except (AcquisitionError, HTTPException, TimeoutError, ConnectionError) as exc:
            if attempt == 2:
                if isinstance(exc, AcquisitionError):
                    raise
                raise AcquisitionError(
                    "Connection interrupted while fetching OGD data"
                ) from None
            time.sleep(2**attempt)


def kenda_url(reference, name, step):
    props = {
        "forecast:reference_datetime": reference.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "forecast:variable": name,
        "forecast:perturbed": False,
        "forecast:horizon": f"P0DT{step:02}H00M00S",
    }
    with _request(f"{ROOT}/search", {"collections": [KENDA], **props}) as response:
        result = json.load(response)
    assets = {}
    for item in result["features"]:
        p = item["properties"]
        valid = reference + step * HOUR
        if (
            item["collection"] != KENDA
            or len(item["assets"]) != 1
            or any(p.get(k) != v for k, v in props.items())
            or p["datetime"] != valid.strftime("%Y-%m-%dT%H:%M:%SZ")
        ):
            raise AcquisitionError(f"Unexpected catalogue record for {name}")
        url = next(iter(item["assets"].values()))["href"]
        parts = urlsplit(url)
        if parts.scheme != "https":
            raise AcquisitionError("Expected HTTPS asset")
        assets[parts.netloc, parts.path] = url
    if len(assets) != 1 or any(
        link["rel"] == "next" for link in result.get("links", [])
    ):
        raise AcquisitionError(f"Missing or ambiguous KENDA {stamp(reference)} {name}")
    return next(iter(assets.values()))


def kenda_asset(folder, reference, name, step):
    folder.mkdir(exist_ok=True, parents=True)
    target = folder / f"{stamp(reference)}-{step}-{name}.grib2"
    digest = target.with_suffix(".sha256")
    if target.exists() and digest.exists():
        if checksum(target) != digest.read_text().strip():
            raise AcquisitionError(f"Damaged cached file {target.name}")
        return target
    with TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / target.name
        with _request(kenda_url(reference, name, step)) as src, path.open("wb") as dst:
            while block := src.read(1024 * 1024):
                dst.write(block)
            if (
                src.getheader("Content-Length")
                and int(src.getheader("Content-Length")) != dst.tell()
            ):
                raise AcquisitionError(f"Truncated {target.name}")
        with path.open("rb") as f:
            if f.read(4) != b"GRIB":
                raise AcquisitionError(f"Unexpected {target.name}")
            f.seek(-4, 2)
            if f.read() != b"7777":
                raise AcquisitionError(f"Truncated {target.name}")
        sidecar = path.with_suffix(".sha256")
        sidecar.write_text(checksum(path) + "\n")
        path.replace(target)
        sidecar.replace(digest)
    return target


def kenda(root, end):
    """Two instantaneous endpoints and the intervening hourly means and totals."""
    specs = [(t, f, 0) for t in (end - HOUR, end) for f in ENDPOINTS]
    specs.extend((end - HOUR, f, 1) for f in BUDGETS)

    def get(spec):
        return retry(lambda: kenda_asset(root / "kenda", *spec))

    with ThreadPoolExecutor(5) as pool:
        return list(pool.map(get, specs))


def icon_specs(request: Request):
    yield "GRID", 0, False
    for field, lead in request.fields():
        yield field, lead, False
        if not request.control:
            yield field, lead, True


def icon(root, request):
    def get(spec):
        return retry(lambda: fetch(root / "icon", request.model, request.cycle, *spec))

    # Probe the last required lead before queuing thousands of assets for a late run.
    specs = list(icon_specs(request))
    last = get(specs.pop())
    with ThreadPoolExecutor(5) as pool:
        return [*pool.map(get, specs), last]
