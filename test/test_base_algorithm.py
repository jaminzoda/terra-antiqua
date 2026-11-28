"""Tests for shared processing-algorithm behavior."""

import os
import tempfile
import unittest
from unittest.mock import Mock

import numpy as np
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsProject,
    QgsSettings,
)
from qgis.PyQt.QtWidgets import QMessageBox

from test.gis_fixtures import create_raster
from test.utilities import get_qgis_app, load_plugin_package

QGIS_APP, _, _, _ = get_qgis_app()
load_plugin_package()

from terra_antiqua.core.base_algorithm import TaBaseAlgorithm


class ExampleAlgorithm(TaBaseAlgorithm):
    def run(self):
        raise RuntimeError("algorithm failed")


class BaseAlgorithmTests(unittest.TestCase):
    def setUp(self):
        self.project = QgsProject.instance()
        self.project.clear()
        self.project.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
        self.settings = QgsSettings()
        self.previous_processing = self.settings.value(
            "PythonPlugins/processing")
        self.settings.setValue("PythonPlugins/processing", "true")
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.project.clear()
        self.temp_dir.cleanup()
        if self.previous_processing is None:
            self.settings.remove("PythonPlugins/processing")
        else:
            self.settings.setValue(
                "PythonPlugins/processing", self.previous_processing)

    def _dialog(self, output_path=""):
        dialog = Mock()
        dialog.outputPath.filePath.return_value = output_path
        dialog.createFeedback.return_value = Mock()
        return dialog

    def test_default_and_selected_output_paths_are_resolved(self):
        dialog = self._dialog()
        algorithm = ExampleAlgorithm(dialog)

        self.assertEqual(os.path.basename(algorithm.out_file_path),
                         "PaleoDEM_modified.tif")
        self.assertEqual(dialog.setDefaultOutFilePath.call_args[0][0],
                         algorithm.out_file_path)

        selected_path = os.path.join(self.temp_dir.name, "selected.tif")
        dialog.outputPath.filePath.return_value = selected_path
        self.assertEqual(algorithm.getOutFilePath(), selected_path)

    def test_named_algorithm_uses_its_default_output_filename(self):
        algorithm = ExampleAlgorithm(self._dialog())

        algorithm.setName("TaCompileTopoBathy")

        self.assertEqual(os.path.basename(algorithm.out_file_path),
                         "Compiled_DEM_Topo+Bathy.tif")

    def test_invalid_selected_output_path_cancels_algorithm(self):
        algorithm = ExampleAlgorithm(self._dialog())
        invalid_path = os.path.join(
            self.temp_dir.name, "missing-directory", "output.tif")
        algorithm.dlg.outputPath.filePath.return_value = invalid_path

        self.assertEqual(algorithm.getOutFilePath(), invalid_path)

        self.assertTrue(algorithm.killed)
        algorithm.feedback.error.assert_called_once()

    def test_expression_context_and_qgis_processing_output_are_available(self):
        algorithm = ExampleAlgorithm(self._dialog())

        self.assertTrue(algorithm.qgis_version)
        self.assertIn(algorithm.processing_output,
                      ("TEMPORARY_OUTPUT", "memory:"))
        self.assertIsNotNone(algorithm.getExpressionContext())

    def test_project_crs_can_be_assigned_or_rejected(self):
        algorithm = ExampleAlgorithm(self._dialog())
        algorithm.crs = QgsCoordinateReferenceSystem()
        algorithm.decisionMessageBox.exec = Mock(
            return_value=QMessageBox.StandardButton.Yes)

        algorithm.checkProjectCrs()

        self.assertTrue(algorithm.crs.isValid())
        self.assertEqual(algorithm.crs.authid(), "EPSG:4326")
        self.assertEqual(self.project.crs().authid(), "EPSG:4326")

        algorithm.crs = QgsCoordinateReferenceSystem()
        algorithm.decisionMessageBox.exec = Mock(
            return_value=QMessageBox.StandardButton.No)
        algorithm.dlg.reject = Mock()

        algorithm.checkProjectCrs()

        algorithm.dlg.reject.assert_called_once_with()

    def test_differing_layer_crs_displays_project_warning(self):
        algorithm = ExampleAlgorithm(self._dialog())
        layer = create_raster(
            os.path.join(self.temp_dir.name, "different-crs.tif"),
            np.ones((2, 2), dtype=np.float32), crs="EPSG:3857")
        self.project.addMapLayer(layer)
        algorithm.informationMessageBox.exec = Mock(
            return_value=QMessageBox.StandardButton.Ok)

        algorithm.checkLayersCrs()

        algorithm.informationMessageBox.exec.assert_called_once()
        self.assertIn("different Coordinate Reference System",
                      algorithm.informationMessageBox.text())

    def test_kill_and_restart_reset_feedback_and_progress(self):
        algorithm = ExampleAlgorithm(self._dialog())
        algorithm.progress_count = 45

        algorithm.kill()

        self.assertTrue(algorithm.killed)
        self.assertTrue(algorithm.feedback.setCanceled.called)
        self.assertEqual(algorithm.progress_count, 0)

        algorithm.startOver()

        self.assertFalse(algorithm.killed)
        self.assertEqual(algorithm.feedback.setCanceled.call_args[0][0], False)

    def test_run_failure_is_rethrown_and_reports_open_output_layer(self):
        path = os.path.join(self.temp_dir.name, "open-output.tif")
        layer = create_raster(path, np.ones((2, 2), dtype=np.float32))
        self.project.addMapLayer(layer)
        algorithm = ExampleAlgorithm(self._dialog())
        algorithm.out_file_path = path

        with self.assertRaisesRegex(RuntimeError, "algorithm failed"):
            algorithm.run()

        algorithm.feedback.error.assert_called_once()
        self.assertIn("open in QGIS",
                      algorithm.feedback.error.call_args[0][0])

    def test_disabled_processing_plugin_displays_warning(self):
        algorithm = ExampleAlgorithm(self._dialog())
        settings = Mock()
        settings.value.return_value = "false"
        algorithm.informationMessageBox.exec = Mock(
            return_value=QMessageBox.StandardButton.Ok)

        algorithm.isProcessingPluginEnabled(settings)

        settings.value.assert_called_once_with("PythonPlugins/processing")
        algorithm.informationMessageBox.exec.assert_called_once()
        self.assertIn("processing plugin",
                      algorithm.informationMessageBox.text())


if __name__ == "__main__":
    unittest.main()
