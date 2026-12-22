"""Advance one verified interval. Always retain absolute rows in the draw stream."""

from dataclasses import replace

import numpy as np
from stradacast import AnalysisState, Balanced

from ..acquisition.ogd import HOUR


def advance(target, epoch, end, points, cells, native, previous, block, threads):
    driver = Balanced(epoch, threads=threads)
    start = end - HOUR
    if (previous is None) != (start == epoch) or native.attrs[
        "cycle"
    ] != start.isoformat():
        raise ValueError("Missing preceding checkpoint or incorrect KENDA interval")

    def inputs():
        if previous:
            for local, state in AnalysisState(previous).blocks(
                points, start, epoch=epoch, block_points=block, threads=threads
            ):
                yield local, state, local.first_row + len(state)
        else:
            mask = points.supported.to_numpy(bool)
            edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
            for left, right in edges.reshape(-1, 2):
                for i in range(int(left), int(right), block):
                    yield replace(driver, first_row=i), None, min(i + block, int(right))

    def updates():
        for local, prior, stop in inputs():
            i = local.first_row
            yield i, local.advance(native, points.iloc[i:stop], cells[i:stop], prior)

    return AnalysisState.write(target, driver, points, end, updates())
