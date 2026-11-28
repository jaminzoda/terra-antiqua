"""Integration tests for the plugin's processing algorithms."""

import os
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsProject,
    QgsSettings,
)
from osgeo import gdal, ogr

from test.gis_fixtures import create_raster, create_vector_layer
from test.utilities import get_qgis_app, load_plugin_package

QGIS_APP, CANVAS, IFACE, _ = get_qgis_app()
load_plugin_package()

from terra_antiqua.core.compat import FIELD_INT, FIELD_STRING
from terra_antiqua.core.compile_tb import TaCompileTopoBathy
from terra_antiqua.core.create_tb import TaCreateTopoBathy
from terra_antiqua.core.modify_tb import TaModifyTopoBathy
from terra_antiqua.core.prepare_masks import TaPrepareMasks
from terra_antiqua.core.remove_arts import TaRemoveArtefacts
from terra_antiqua.core.set_pls import TaSetPaleoshorelines
from terra_antiqua.core.standard_proc import TaStandardProcessing
from terra_antiqua.gui.compile_tb_dlg import TaCompileTopoBathyDlg
from terra_antiqua.gui.create_tb_dlg import TaCreateTopoBathyDlg
from terra_antiqua.gui.modify_tb_dlg import TaModifyTopoBathyDlg
from terra_antiqua.gui.prepare_masks_dlg import TaPrepareMasksDlg
from terra_antiqua.gui.remove_arts_dlg import TaRemoveArtefactsDlg
from terra_antiqua.gui.set_pls_dlg import TaSetPaleoshorelinesDlg
from terra_antiqua.gui.standard_proc_dlg import TaStandardProcessingDlg


class ProcessingAlgorithmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        settings = QgsSettings()
        cls._old_processing_setting = settings.value("PythonPlugins/processing")
        settings.setValue("PythonPlugins/processing", "true")

    @classmethod
    def tearDownClass(cls):
        settings = QgsSettings()
        if cls._old_processing_setting is None:
            settings.remove("PythonPlugins/processing")
        else:
            settings.setValue(
                "PythonPlugins/processing", cls._old_processing_setting)

    def setUp(self):
        self.project = QgsProject.instance()
        self.project.clear()
        self.project.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.project.clear()
        self.temp_dir.cleanup()

    def add_raster(self, name="base.tif", values=None):
        if values is None:
            values = np.arange(100, dtype=np.float32).reshape((10, 10))
        layer = create_raster(os.path.join(self.temp_dir.name, name), values)
        layer.setName(name)
        self.project.addMapLayer(layer)
        return layer, np.asarray(values, dtype=np.float32)

    def add_mask(self, geometry, fields=None, attributes=None, name="Masks"):
        layer = create_vector_layer(
            "Polygon", name, geometry,
            fields=fields or [("id", FIELD_INT), ("Expression", FIELD_STRING)],
            attributes=attributes or [1, "H > 1000"])
        self.project.addMapLayer(layer)
        return layer

    def set_output(self, dialog, file_name):
        path = os.path.join(self.temp_dir.name, file_name)
        dialog.outputPath.setFilePath(path)
        return path

    def test_compile_algorithm_writes_merged_raster(self):
        raster, values = self.add_raster()
        dialog = TaCompileTopoBathyDlg()
        dialog.tableWidget.cellWidget(0, 0).setLayer(raster)
        output_path = self.set_output(dialog, "compiled.tif")
        algorithm = TaCompileTopoBathy(dialog)
        results = []
        algorithm.finished.connect(
            lambda success, path: results.append((success, path)))

        algorithm.run()

        self.assertEqual(results, [(True, output_path)])
        output = gdal.Open(output_path)
        self.assertIsNotNone(output)
        np.testing.assert_array_equal(
            output.GetRasterBand(1).ReadAsArray(), values)
        output = None
        algorithm.kill()
        algorithm.startOver()
        self.assertFalse(algorithm.killed)
        self.assertFalse(algorithm.feedback.canceled)
        dialog.close()

    def test_compile_rejects_mismatched_raster_dimensions(self):
        first, _ = self.add_raster("first.tif")
        second, _ = self.add_raster(
            "second.tif", np.ones((8, 10), dtype=np.float32))
        dialog = TaCompileTopoBathyDlg()
        dialog.addRow(1)
        dialog.tableWidget.cellWidget(0, 0).setLayer(first)
        dialog.tableWidget.cellWidget(1, 0).setLayer(second)
        algorithm = TaCompileTopoBathy(dialog)

        algorithm.getParameters()

        self.assertTrue(algorithm.killed)
        dialog.close()

    def test_prepare_masks_writes_category_field(self):
        geometry = "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))"
        mask = self.add_mask(geometry)
        dialog = TaPrepareMasksDlg()
        dialog.tableWidget.cellWidget(0, 0).setLayer(mask)
        dialog.tableWidget.cellWidget(0, 1).setCurrentText("Coastline")
        output_path = self.set_output(dialog, "prepared.shp")
        algorithm = TaPrepareMasks(dialog)
        results = []
        algorithm.finished.connect(
            lambda success, path: results.append((success, path)))

        algorithm.run()

        result = ogr.Open(output_path)
        result_layer = result.GetLayer(0)
        self.assertEqual(results, [(True, output_path)])
        self.assertEqual(result_layer.GetFeatureCount(), 1)
        category_index = result_layer.GetLayerDefn().GetFieldIndex("Category")
        self.assertGreaterEqual(category_index, 0)
        self.assertEqual(
            result_layer.GetNextFeature().GetField(category_index), "Coastline")
        result = None
        dialog.close()

    def test_modify_algorithm_changes_only_masked_pixels(self):
        raster, source_values = self.add_raster()
        mask = self.add_mask(
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))")
        dialog = TaModifyTopoBathyDlg()
        dialog.baseTopoBox.setLayer(raster)
        dialog.masksBox.setLayer(mask)
        dialog.formulaField.lineEdit.setValue("H * 2")
        output_path = self.set_output(dialog, "modified.tif")
        algorithm = TaModifyTopoBathy(dialog)
        results = []
        algorithm.finished.connect(
            lambda success, path: results.append((success, path)))

        algorithm.run()

        self.assertEqual(results, [(True, output_path)])
        output = gdal.Open(output_path)
        result_values = output.GetRasterBand(1).ReadAsArray()
        output = None
        self.assertEqual(result_values.shape, source_values.shape)
        self.assertEqual(result_values[5, 5], source_values[5, 5] * 2)
        self.assertEqual(result_values[0, 0], source_values[0, 0])
        dialog.close()

    def test_create_algorithm_loads_topography_and_mask_features(self):
        raster, _ = self.add_raster()
        mask = self.add_mask(
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))")
        dialog = TaCreateTopoBathyDlg()
        dialog.baseTopoBox.setLayer(raster)
        dialog.masksBox.setLayer(mask)
        algorithm = TaCreateTopoBathy(dialog)

        algorithm.getParameters()

        self.assertFalse(algorithm.killed)
        self.assertEqual(algorithm.width, 10)
        self.assertEqual(algorithm.height, 10)
        self.assertEqual(len(list(algorithm.features)), 1)
        self.assertIn("id", [field.name().lower()
                             for field in mask.fields()])
        dialog.close()

    def test_paleoshoreline_algorithm_rejects_empty_mask(self):
        raster, _ = self.add_raster()
        empty_mask = create_vector_layer(
            "Polygon", "Empty masks",
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))")
        empty_mask.dataProvider().deleteFeatures(
            [feature.id() for feature in empty_mask.getFeatures()])
        self.project.addMapLayer(empty_mask)
        dialog = TaSetPaleoshorelinesDlg()
        dialog.baseTopoBox.setLayer(raster)
        dialog.masksBox.setLayer(empty_mask)
        algorithm = TaSetPaleoshorelines(dialog)

        algorithm.run()

        self.assertTrue(algorithm.killed)
        self.assertTrue(algorithm.feedback.canceled)
        dialog.close()

    def test_remove_artefacts_writes_output_raster(self):
        raster, values = self.add_raster()
        mask = self.add_mask(
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))")
        dialog = TaRemoveArtefactsDlg()
        dialog.exprLineEdit.lineEdit.setValue("H > 1000")
        output_path = self.set_output(dialog, "artefacts-removed.tif")
        algorithm = TaRemoveArtefacts(dialog, IFACE)
        algorithm.setInputLayer(mask)
        results = []
        algorithm.finished.connect(
            lambda success, path: results.append((success, path)))

        algorithm.run()

        self.assertEqual(results, [(True, output_path)])
        output = gdal.Open(output_path)
        np.testing.assert_array_equal(
            output.GetRasterBand(1).ReadAsArray(), values)
        output = None
        dialog.close()

    def test_standard_processing_dispatches_each_operation(self):
        dialog = TaStandardProcessingDlg()
        algorithm = TaStandardProcessing(dialog)
        operations = {
            "Fill gaps": "fillGaps",
            "Copy/Paste raster": "copyPasteRaster",
            "Smooth raster": "smoothRaster",
            "Isostatic compensation": "isostaticCompensation",
            "Set new sea level": "setSeaLevel",
            "Calculate bathymetry": "calculateBathymetry",
            "Change map symbology": "changeMapSymbology",
        }

        for operation, method_name in operations.items():
            with self.subTest(operation=operation):
                dialog.processingTypeBox.setCurrentText(operation)
                with patch.object(algorithm, method_name) as method:
                    algorithm.run()
                method.assert_called_once_with()
        dialog.close()


if __name__ == "__main__":
    unittest.main()
