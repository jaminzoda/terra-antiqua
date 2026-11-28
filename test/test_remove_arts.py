"""Tests for artefact-removal helpers and provider result handling."""

import os
import gc
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsGeometry,
    QgsProject,
    QgsSettings,
    QgsVectorLayer,
)

from test.gis_fixtures import create_raster
from test.utilities import get_qgis_app, load_plugin_package

QGIS_APP, _, _, _ = get_qgis_app()
load_plugin_package()

from terra_antiqua.core.algorithm_provider import (
    TaRemoveArtefactsAlgProvider,
    releaseDefaultOutput,
    restoreReleasedOutput,
)
from terra_antiqua.core.remove_arts import (
    TaFeatureSink,
    TaRemoveArtefacts,
)


class RemoveArtefactsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = QgsSettings()
        cls.previous_processing = cls.settings.value(
            "PythonPlugins/processing")
        cls.settings.setValue("PythonPlugins/processing", "true")

    @classmethod
    def tearDownClass(cls):
        if cls.previous_processing is None:
            cls.settings.remove("PythonPlugins/processing")
        else:
            cls.settings.setValue(
                "PythonPlugins/processing", cls.previous_processing)

    def setUp(self):
        self.project = QgsProject.instance()
        self.project.clear()
        self.project.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.project.clear()
        self.temp_dir.cleanup()

    def _algorithm(self, raster=None):
        dialog = Mock()
        dialog.outputPath.filePath.return_value = ""
        dialog.createFeedback.return_value = Mock()
        iface = Mock()
        iface.mapCanvas().layers.return_value = [raster] if raster else []
        algorithm = TaRemoveArtefacts(dialog, iface)
        algorithm.out_file_path = os.path.join(
            self.temp_dir.name, "removed.tif")
        return algorithm

    def test_feature_sink_preserves_geometry_attributes_and_resets(self):
        sink = TaFeatureSink(QgsCoordinateReferenceSystem("EPSG:4326"))
        geometry = QgsGeometry.fromWkt(
            "POLYGON ((0 0, 1 0, 1 1, 0 1, 0 0))")

        sink.createFeature(geometry, "H > 10")
        sink.createFeature(geometry, "nodata")

        self.assertEqual(sink.getVectorLayer().featureCount(), 2)
        features = list(sink.getVectorLayer().getFeatures())
        self.assertEqual([feature["ID"] for feature in features], [1, 2])
        self.assertEqual(
            [feature["Expression"] for feature in features],
            ["H > 10", "nodata"])

        sink.cleanFeatureSink()

        self.assertEqual(sink.getVectorLayer().featureCount(), 0)

    def test_expression_evaluation_supports_comparison_and_nodata(self):
        raster = create_raster(
            os.path.join(self.temp_dir.name, "topography.tif"),
            np.array([[1, -9999], [3, 4]], dtype=np.float32))
        self.project.addMapLayer(raster)
        algorithm = self._algorithm(raster)
        values = np.array([[1, -9999], [3, 4]], dtype=np.float32)

        comparison = algorithm.prepareExpression(values, "H > 2")
        no_data = algorithm.prepareExpression(values, "nodata")

        np.testing.assert_array_equal(
            comparison, np.array([[False, False], [True, True]]))
        np.testing.assert_array_equal(
            no_data, np.array([[False, True], [False, False]]))

    def test_missing_visible_raster_is_reported(self):
        algorithm = self._algorithm()

        with self.assertRaisesRegex(Exception, "no visible raster"):
            algorithm.getTopoLayer()

    def test_empty_provider_input_reports_warning_and_finishes(self):
        provider = TaRemoveArtefactsAlgProvider.__new__(
            TaRemoveArtefactsAlgProvider)
        provider.toolPoly = Mock(geometry=None)
        provider.feature_sink = Mock()
        provider.vl = QgsVectorLayer(
            "Polygon?crs=EPSG:4326", "Empty", "memory")
        provider.feature_sink.getVectorLayer.return_value = provider.vl
        provider.thread = Mock()
        provider.thread.feedback = Mock()
        provider.finish = Mock()
        provider.released_output = None

        provider.start()

        provider.thread.feedback.warning.assert_called_once()
        provider.finish.assert_called_once_with()
        provider.thread.start.assert_not_called()

    def test_successful_provider_result_adds_raster_and_finishes(self):
        raster = create_raster(
            os.path.join(self.temp_dir.name, "output.tif"),
            np.ones((2, 2), dtype=np.float32))
        provider = TaRemoveArtefactsAlgProvider.__new__(
            TaRemoveArtefactsAlgProvider)
        provider.released_output = None
        provider.iface = Mock()
        provider.iface.addRasterLayer.return_value = raster
        provider.thread = Mock()
        provider.finish = Mock()

        with patch(
                "terra_antiqua.core.algorithm_provider.setRasterSymbology") as style:
            provider.addResult(True, raster.source())

        provider.iface.addRasterLayer.assert_called_once_with(
            raster.source(), "output", "gdal")
        style.assert_called_once_with(raster)
        provider.thread.feedback.info.assert_called()
        provider.finish.assert_called_once_with()
        style.reset_mock()
        style = None
        provider.iface.addRasterLayer.return_value = None
        raster = None
        gc.collect()

    def test_failed_provider_result_cancels_dialog(self):
        provider = TaRemoveArtefactsAlgProvider.__new__(
            TaRemoveArtefactsAlgProvider)
        provider.released_output = None
        provider.dlg = Mock()

        provider.addResult(False, "")

        provider.dlg.cancelEvent.assert_called_once_with()

    def test_secondary_vector_output_is_added_and_styled(self):
        vector = QgsVectorLayer(
            "Polygon?crs=EPSG:4326", "Secondary", "memory")
        provider = TaRemoveArtefactsAlgProvider.__new__(
            TaRemoveArtefactsAlgProvider)
        provider.iface = Mock()
        provider.iface.addVectorLayer.return_value = vector
        provider.thread = Mock()

        with patch(
                "terra_antiqua.core.algorithm_provider.setVectorSymbology") as style:
            provider.addSecondaryOutputToProject("masks.shp")

        provider.iface.addVectorLayer.assert_called_once_with(
            "masks.shp", "masks", "ogr")
        style.assert_called_once_with(vector)
        provider.thread.feedback.info.assert_called_once()

    def test_provider_cleanup_resets_tool_and_settings(self):
        provider = TaRemoveArtefactsAlgProvider.__new__(
            TaRemoveArtefactsAlgProvider)
        provider.iface = Mock()
        provider.toolPoly = Mock()
        provider.rbCollection = []
        provider.pointCollection = []
        provider.vertexCollection = []
        provider.feature_sink = Mock()
        provider.settings = Mock()
        provider.settings.removeArtefactsChecked = True
        provider.nFeatures = 4

        provider.clean()

        provider.iface.actionPan().trigger.assert_called_once_with()
        provider.toolPoly.removePolygons.assert_called_once_with([], [], [])
        provider.feature_sink.cleanFeatureSink.assert_called_once_with()
        self.assertEqual(provider.nFeatures, 0)
        self.assertFalse(provider.settings.removeArtefactsChecked)

    def test_unwritten_released_output_keeps_previous_layer_copy(self):
        path = os.path.join(self.temp_dir.name, "previous.tif")
        layer = create_raster(path, np.ones((2, 2), dtype=np.float32))
        self.project.addMapLayer(layer)
        thread = Mock()
        thread.getOutFilePath.return_value = path
        thread.dlg.outputPath.filePath.return_value = ""

        released = releaseDefaultOutput(thread)
        os.remove(path)
        restoreReleasedOutput(released)

        self.assertTrue(os.path.isfile(layer.source()))
        self.assertTrue(os.path.isdir(released["copy_dir"]))
        self.project.removeMapLayer(layer.id())
        layer = None
        shutil.rmtree(released["copy_dir"])


if __name__ == "__main__":
    unittest.main()
