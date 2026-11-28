"""Focused tests for standard-processing operation behavior."""

import gc
import os
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from osgeo import gdal
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsProject,
    QgsSettings,
)

from test.gis_fixtures import create_raster, create_vector_layer
from test.utilities import get_qgis_app, load_plugin_package

QGIS_APP, _, _, _ = get_qgis_app()
load_plugin_package()

from terra_antiqua.core.standard_proc import TaStandardProcessing
from terra_antiqua.gui.standard_proc_dlg import TaStandardProcessingDlg


class StandardProcessingTests(unittest.TestCase):
    def setUp(self):
        self.project = QgsProject.instance()
        self.project.clear()
        self.project.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
        self.settings = QgsSettings()
        self.previous_processing = self.settings.value(
            "PythonPlugins/processing")
        self.settings.setValue("PythonPlugins/processing", "true")
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dialog = TaStandardProcessingDlg()
        self.algorithm = TaStandardProcessing(self.dialog)

    def tearDown(self):
        self.dialog.close()
        self.project.clear()
        self.input_layer = None
        gc.collect()
        self.temp_dir.cleanup()
        if self.previous_processing is None:
            self.settings.remove("PythonPlugins/processing")
        else:
            self.settings.setValue(
                "PythonPlugins/processing", self.previous_processing)

    def _add_raster(self, name, values):
        layer = create_raster(
            os.path.join(self.temp_dir.name, name), values)
        self.project.addMapLayer(layer)
        self.input_layer = layer
        self.dialog.baseTopoBox.setLayer(layer)
        return layer

    def test_fill_gaps_fixed_value_passes_mask_and_value_to_utility(self):
        raster = self._add_raster(
            "base.tif", np.ones((3, 3), dtype=np.float32))
        mask = create_vector_layer(
            "Polygon", "Fill mask",
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))")
        self.project.addMapLayer(mask)
        output_path = os.path.join(self.temp_dir.name, "filled.tif")
        self.algorithm.out_file_path = output_path
        self.dialog.fillingTypeBox.setCurrentText("Fixed value")
        self.dialog.fillingValueSpinBox.setValue(123)
        self.dialog.interpInsidePolygonCheckBox.setChecked(True)
        self.dialog.masksBox.setLayer(mask)
        results = []
        self.algorithm.finished.connect(
            lambda success, path: results.append((success, path)))

        with patch(
                "terra_antiqua.core.standard_proc.fillNoDataWithAFixedValue",
                return_value=output_path) as fill:
            self.algorithm.fillGaps()

        fill.assert_called_once_with(raster, 123, mask, output_path)
        self.assertEqual(results, [(True, output_path)])

    def test_fill_gaps_interpolation_uses_mask_when_requested(self):
        raster = self._add_raster(
            "interpolation-source.tif", np.ones((3, 3), dtype=np.float32))
        mask = create_vector_layer(
            "Polygon", "Interpolation mask",
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))")
        self.project.addMapLayer(mask)
        output_path = os.path.join(self.temp_dir.name, "interpolated.tif")
        self.algorithm.out_file_path = output_path
        self.dialog.fillingTypeBox.setCurrentText("Interpolation")
        self.dialog.interpInsidePolygonCheckBox.setChecked(True)
        self.dialog.masksBox.setLayer(mask)
        results = []
        self.algorithm.finished.connect(
            lambda success, path: results.append((success, path)))

        with patch(
                "terra_antiqua.core.standard_proc.fillNoDataInPolygon",
                return_value=output_path) as fill:
            self.algorithm.fillGaps()

        fill.assert_called_once_with(raster, mask, output_path)
        self.assertEqual(results, [(True, output_path)])

    def test_copy_paste_raster_changes_only_masked_pixels(self):
        target_values = np.array([[1, 2], [3, 4]], dtype=np.float32)
        source_values = np.array([[10, 20], [30, 40]], dtype=np.float32)
        target = self._add_raster("target.tif", target_values)
        source = create_raster(
            os.path.join(self.temp_dir.name, "source.tif"), source_values)
        mask = create_vector_layer(
            "Polygon", "Copy mask",
            "POLYGON ((-5 5, -4 5, -4 4, -5 4, -5 5))")
        self.project.addMapLayer(source)
        self.project.addMapLayer(mask)
        self.dialog.copyFromRasterBox.setLayer(source)
        self.dialog.copyFromMaskBox.setLayer(mask)
        output_path = os.path.join(self.temp_dir.name, "copied.tif")
        self.algorithm.out_file_path = output_path
        results = []
        self.algorithm.finished.connect(
            lambda success, path: results.append((success, path)))

        self.algorithm.copyPasteRaster()

        self.assertEqual(results, [(True, output_path)])
        output = gdal.Open(output_path)
        result = output.GetRasterBand(1).ReadAsArray()
        output = None
        self.assertEqual(result[0, 0], source_values[0, 0])
        np.testing.assert_array_equal(result[1:, :], target_values[1:, :])
        self.assertEqual(result[0, 1], target_values[0, 1])
        source = None

    def test_sea_level_shift_writes_expected_values(self):
        values = np.array([[0, 10], [20, 30]], dtype=np.float32)
        raster = self._add_raster("topography.tif", values)
        output_path = os.path.join(self.temp_dir.name, "sea-level.tif")
        self.algorithm.out_file_path = output_path
        self.dialog.seaLevelShiftBox.setValue(10)
        results = []
        self.algorithm.finished.connect(
            lambda success, path: results.append((success, path)))

        with patch("terra_antiqua.core.standard_proc.TaProgressImitation") as progress:
            self.algorithm.setSeaLevel()

        progress.return_value.start.assert_called_once_with()
        self.assertEqual(results, [(True, output_path)])
        output = gdal.Open(output_path)
        np.testing.assert_array_equal(
            output.GetRasterBand(1).ReadAsArray(), values - 10)
        output = None
        raster = None

    def test_bathymetry_calculation_handles_shallow_and_deep_ocean_ages(self):
        ages = np.array([[150, 200]], dtype=np.float32)
        self._add_raster("age.tif", ages)
        output_path = os.path.join(self.temp_dir.name, "bathymetry.tif")
        self.algorithm.out_file_path = output_path
        self.dialog.reconstructionTime.setValue(100)
        self.dialog.ageRasterTime.setValue(0)
        results = []
        self.algorithm.finished.connect(
            lambda success, path: results.append((success, path)))

        self.algorithm.calculateBathymetry()

        self.assertEqual(results, [(True, output_path)])
        output = gdal.Open(output_path)
        result = output.GetRasterBand(1).ReadAsArray()
        output = None
        remaining_age = 150 - (
            self.dialog.reconstructionTime.value()
            - self.dialog.ageRasterTime.value())
        self.assertAlmostEqual(
            result[0, 0], -2620 - 330 * np.sqrt(remaining_age), places=3)
        self.assertEqual(result[0, 1], -5750)

    def test_change_map_symbology_reports_success_without_file_output(self):
        raster = self._add_raster(
            "styled.tif", np.arange(4, dtype=np.float32).reshape((2, 2)))
        self.dialog.colorPalette.setCurrentIndex(0)
        results = []
        self.algorithm.finished.connect(
            lambda success, path: results.append((success, path)))

        with patch(
                "terra_antiqua.core.standard_proc.setRasterSymbology") as style:
            self.algorithm.changeMapSymbology()

        style.assert_called_once_with(raster, self.dialog.colorPalette.currentText())
        self.assertEqual(results, [(True, "")])


if __name__ == "__main__":
    unittest.main()
