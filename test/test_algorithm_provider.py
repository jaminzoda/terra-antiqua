"""Tests for processing-provider and output-layer lifecycle behavior."""

import os
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
from qgis.core import QgsProject

from test.gis_fixtures import create_raster, create_vector_layer
from test.utilities import get_qgis_app, load_plugin_package

QGIS_APP, _, _, _ = get_qgis_app()
load_plugin_package()

from terra_antiqua.core.algorithm_provider import (
    TaAlgorithmProvider,
    releaseDefaultOutput,
    restoreReleasedOutput,
)


class AlgorithmProviderTests(unittest.TestCase):
    def setUp(self):
        self.project = QgsProject.instance()
        self.project.clear()
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.project.clear()
        self.temp_dir.cleanup()

    def _loaded_output(self):
        path = os.path.join(self.temp_dir.name, "previous.tif")
        layer = create_raster(path, np.ones((3, 3), dtype=np.float32))
        self.project.addMapLayer(layer)
        return path, layer

    def _output_thread(self, path, selected_output=""):
        thread = Mock()
        thread.getOutFilePath.return_value = path
        thread.dlg.outputPath.filePath.return_value = selected_output
        return thread

    def test_default_output_is_temporarily_released_and_restored(self):
        path, layer = self._loaded_output()
        original_source = layer.source()
        thread = self._output_thread(path)

        released = releaseDefaultOutput(thread)

        self.assertIsNotNone(released)
        self.assertNotEqual(layer.source(), original_source)
        self.assertTrue(os.path.isfile(layer.source()))
        self.assertTrue(os.path.isdir(released["copy_dir"]))

        restoreReleasedOutput(released)

        self.assertEqual(layer.source(), original_source)
        self.assertFalse(os.path.exists(released["copy_dir"]))

    def test_user_selected_output_is_never_released(self):
        path, layer = self._loaded_output()
        original_source = layer.source()
        thread = self._output_thread(path, "C:/user-selected/output.tif")

        self.assertIsNone(releaseDefaultOutput(thread))
        self.assertEqual(layer.source(), original_source)

    def test_finish_adds_successful_output_and_closes_dialog(self):
        provider = TaAlgorithmProvider.__new__(TaAlgorithmProvider)
        provider.released_output = None
        provider.dlg = Mock()
        provider.add_result = Mock()
        provider.stop = Mock()

        provider.finish(True, "output.tif")

        provider.add_result.assert_called_once_with("output.tif")
        provider.dlg.finishEvent.assert_called_once_with()
        provider.stop.assert_not_called()

    def test_finish_stops_uncanceled_failed_run(self):
        provider = TaAlgorithmProvider.__new__(TaAlgorithmProvider)
        provider.released_output = None
        provider.dlg = Mock()
        provider.dlg.isCanceled.return_value = False
        provider.stop = Mock()

        provider.finish(False, "")

        provider.stop.assert_called_once_with()

    def test_start_restarts_a_stopped_thread(self):
        provider = TaAlgorithmProvider.__new__(TaAlgorithmProvider)
        provider.released_output = None
        provider.thread = Mock()
        provider.thread.isRunning.return_value = False

        provider.start()

        provider.thread.startOver.assert_called_once_with()
        provider.thread.start.assert_called_once_with()

    def test_add_result_loads_raster_and_applies_symbology(self):
        path, output_layer = self._loaded_output()
        provider = TaAlgorithmProvider.__new__(TaAlgorithmProvider)
        provider.iface = Mock()
        provider.iface.addRasterLayer.return_value = output_layer
        provider.thread = Mock()

        with patch(
                "terra_antiqua.core.algorithm_provider.setRasterSymbology") as style:
            provider.add_result(path)

        provider.iface.addRasterLayer.assert_called_once_with(
            path, "previous", "gdal")
        style.assert_called_once_with(output_layer)
        self.assertTrue(provider.thread.feedback.info.called)

    def test_add_result_loads_vector_and_applies_symbology(self):
        output_layer = create_vector_layer(
            "Polygon", "Output",
            "POLYGON ((0 0, 1 0, 1 1, 0 1, 0 0))")
        provider = TaAlgorithmProvider.__new__(TaAlgorithmProvider)
        provider.iface = Mock()
        provider.iface.addVectorLayer.return_value = output_layer
        provider.thread = Mock()

        with patch(
                "terra_antiqua.core.algorithm_provider.setVectorSymbology") as style:
            provider.add_result("output.shp")

        provider.iface.addVectorLayer.assert_called_once_with(
            "output.shp", "output", "ogr")
        style.assert_called_once_with(output_layer)
        self.assertTrue(provider.thread.feedback.info.called)


if __name__ == "__main__":
    unittest.main()
