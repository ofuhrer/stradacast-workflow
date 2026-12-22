"""Smoke checks for the installed core without live data."""

from unittest import TestCase

from stradacast import AnalysisState, Forecast, Result


class CoreContract(TestCase):
    def test_run_and_checkpoint_interfaces(self):
        for method in (
            Forecast.from_config,
            Forecast.prepare,
            Forecast.validate,
            Forecast.run,
            AnalysisState.write,
            AnalysisState.blocks,
            Result.latest,
            Result.verify,
        ):
            self.assertTrue(callable(method))
