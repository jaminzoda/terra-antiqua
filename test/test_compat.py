"""Tests for QGIS and Qt compatibility helpers."""

import os
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
from osgeo import gdal, ogr
from qgis.core import QgsCoordinateReferenceSystem, QgsVectorLayer

from test.gis_fixtures import create_vector_layer
from test.utilities import get_qgis_app, load_plugin_package

QGIS_APP, _, _, _ = get_qgis_app()
load_plugin_package()

from terra_antiqua.core.compat import (
    FIELD_DOUBLE,
    FIELD_INT,
    FIELD_STRING,
    VECTOR_WRITER_NO_ERROR,
    alg_id,
    delete_raster_file,
    enum_to_int,
    icon_path,
    write_vector_layer,
)


class CompatibilityHelpersTest(unittest.TestCase):
    def test_field_types_are_available(self):
        self.assertIsNotNone(FIELD_INT)
        self.assertIsNotNone(FIELD_DOUBLE)
        self.assertIsNotNone(FIELD_STRING)

    def test_enum_to_int_handles_qt_style_enums(self):
        class EnumValue:
            value = 7

        self.assertEqual(enum_to_int(EnumValue()), 7)
        self.assertEqual(enum_to_int(3), 3)

    def test_icon_path_is_absolute_and_exists(self):
        path = icon_path("logo.png")
        self.assertTrue(os.path.isabs(path))
        self.assertTrue(os.path.isfile(path))

    def test_algorithm_id_prefers_registered_candidate(self):
        self.assertEqual(
            alg_id("native:buffer", "qgis:buffer"), "native:buffer")

    def test_algorithm_id_uses_first_candidate_if_none_are_registered(self):
        registry = Mock()
        registry.algorithmById.return_value = None
        with patch(
                "terra_antiqua.core.compat.QgsApplication.processingRegistry",
                return_value=registry):
            self.assertEqual(
                alg_id("not:registered", "also:missing"), "not:registered")

    def test_vector_writer_transforms_and_writes_a_layer(self):
        layer = create_vector_layer(
            "Polygon", "Writer input",
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))")
        target_crs = QgsCoordinateReferenceSystem("EPSG:3857")

        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "writer-output.geojson")
            error, message = write_vector_layer(
                layer, path, "UTF-8", target_crs, "GeoJSON")

            self.assertEqual(error, VECTOR_WRITER_NO_ERROR)
            self.assertTrue(os.path.isfile(path), message)
            written = ogr.Open(path)
            self.assertEqual(written.GetLayer(0).GetFeatureCount(), 1)
            self.assertIn("3857", written.GetLayer(0).GetSpatialRef().GetAuthorityCode(None))
            written = None

    def test_raster_deletion_handles_missing_and_existing_files(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "delete-me.tif")
            dataset = gdal.GetDriverByName("GTiff").Create(
                path, 2, 2, 1, gdal.GDT_Float32)
            dataset.GetRasterBand(1).WriteArray(
                np.array([[1, 2], [3, 4]], dtype=np.float32))
            dataset = None

            self.assertTrue(delete_raster_file(path))
            self.assertFalse(os.path.exists(path))
            self.assertTrue(delete_raster_file(path))

    def test_raster_deletion_reports_a_file_that_is_still_locked(self):
        class NoDeleteDriver:
            def Delete(self, path):
                return None

        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "locked.tif")
            with open(path, "wb") as target:
                target.write(b"test")
            feedback = Mock()
            with patch("osgeo.gdal.GetDriverByName",
                       return_value=NoDeleteDriver()), patch(
                           "os.remove",
                           side_effect=PermissionError("file is locked")):
                self.assertFalse(delete_raster_file(path, feedback))

            self.assertTrue(os.path.exists(path))
            feedback.info.assert_called_once()
            os.remove(path)


if __name__ == "__main__":
    unittest.main()
