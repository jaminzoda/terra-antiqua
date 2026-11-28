"""Tests for array and output-path utility functions."""

import os
import gc
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
from osgeo import gdal
from qgis.PyQt.QtCore import QVariant
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsFeature,
    QgsGeometry,
    QgsProject,
    QgsRasterLayer,
    QgsSingleBandPseudoColorRenderer,
)

from test.gis_fixtures import create_raster, create_vector_layer
from test.utilities import get_qgis_app, load_plugin_package

QGIS_APP, _, _, _ = get_qgis_app()
load_plugin_package()

from terra_antiqua.core.compat import FIELD_INT
from terra_antiqua.core.utils import (
    assignUniqueIds,
    bufferAroundGeometries,
    fillNoData,
    fillNoDataInPolygon,
    fillNoDataWithAFixedValue,
    generateUniqueIds,
    isPathValid,
    modMinMax,
    modFormula,
    modRescale,
    polygonsToPolylines,
    polylinesToPolygons,
    polygonOverlapCheck,
    randomPointsInPolygon,
    rasterSmoothingInPolygon,
    rasterSmoothing,
    reprojectVectorLayer,
    refactorFields,
    setRasterSymbology,
    setVectorSymbology,
    smoothArrayWithWrapping,
    vectorToRaster,
)


class CoreUtilitiesTest(unittest.TestCase):
    def setUp(self):
        self.project = QgsProject.instance()
        self.project.clear()

    def tearDown(self):
        self.project.clear()

    def test_mod_formula_applies_formula_to_full_array(self):
        elevations = np.array([[0.0, 1.0], [2.0, 3.0]])
        expected = elevations * 2

        result = modFormula(elevations, "H * 2")

        np.testing.assert_array_equal(result, expected)

    def test_mod_formula_limits_changes_to_range(self):
        elevations = np.array([0.0, 2.0, 4.0])

        result = modFormula(elevations, "H * 2", min=1, max=3)

        np.testing.assert_array_equal(result, np.array([0.0, 4.0, 4.0]))

    def test_mod_min_max_and_rescale_transform_values(self):
        values = np.array([0.0, 2.0, 5.0, 10.0])

        flattened = modMinMax(values.copy(), 2, 8)
        rescaled = modRescale(values.copy(), -1, 1)

        np.testing.assert_allclose(flattened, [0.0, 2.0, 4.25, 8.0])
        np.testing.assert_allclose(rescaled, [-1.0, -0.6, 0.0, 1.0])
        with self.assertRaisesRegex(ValueError, "input Array is empty"):
            modRescale(np.array([]), 0, 1)

    def test_output_path_validation_checks_extension_and_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            raster_path = os.path.join(directory, "output.tif")
            self.assertEqual(isPathValid(raster_path, "raster"), (True, ""))

            valid, message = isPathValid(
                os.path.join(directory, "output.txt"), "raster")
            self.assertFalse(valid)
            self.assertIn(".tif", message)

    def test_fill_nodata_interpolates_missing_pixels(self):
        with tempfile.TemporaryDirectory() as directory:
            values = np.arange(25, dtype=np.float32).reshape((5, 5))
            values[2, 2] = -9999
            values[0, 0] = -9999
            raster = create_raster(
                os.path.join(directory, "gaps.tif"), values)
            output_path = os.path.join(directory, "interpolated.tif")

            result_path = fillNoData(raster, output_path)

            output = gdal.Open(result_path)
            output_values = output.GetRasterBand(1).ReadAsArray()
            self.assertTrue(np.isfinite(output_values[2, 2]))
            output = None
            raster = None

    def test_fixed_value_fill_can_be_limited_by_polygon(self):
        with tempfile.TemporaryDirectory() as directory:
            values = np.arange(25, dtype=np.float32).reshape((5, 5))
            values[2, 2] = -9999
            values[0, 0] = -9999
            raster = create_raster(
                os.path.join(directory, "masked-gaps.tif"), values,
                geotransform=(-2, 1, 0, 2, 0, -1))
            mask = create_vector_layer(
                "Polygon", "Fill mask",
                "POLYGON ((-1 1, 1 1, 1 -1, -1 -1, -1 1))")
            output_path = os.path.join(directory, "fixed-fill.tif")

            result_path = fillNoDataWithAFixedValue(
                raster, -5, mask, output_path)

            output = gdal.Open(result_path)
            output_values = output.GetRasterBand(1).ReadAsArray()
            self.assertEqual(output_values[2, 2], -5)
            self.assertTrue(np.isnan(output_values[0, 0]))
            output = None
            raster = None

    def test_vector_rasterization_maps_polygon_to_requested_grid(self):
        mask = create_vector_layer(
            "Polygon", "Rasterize mask",
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))")

        result = vectorToRaster(
            mask, (-5, 1, 0, 5, 0, -1), 10, 10, no_data=0)

        self.assertEqual(result.shape, (10, 10))
        self.assertEqual(result[5, 5], 1)
        self.assertEqual(result[0, 0], 0)

    def test_vector_rasterization_burns_selected_attribute(self):
        layer = create_vector_layer(
            "Polygon", "Burn values",
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))",
            fields=[("elevation", QVariant.Int)], attributes=[17])

        result = vectorToRaster(
            layer, (-5, 1, 0, 5, 0, -1), 10, 10,
            field_to_burn="elevation", no_data=0)

        self.assertEqual(result[5, 5], 17)
        self.assertEqual(result[0, 0], 0)

    def test_polygon_line_conversion_and_reprojection(self):
        polygon = create_vector_layer(
            "Polygon", "Conversion polygon",
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))")
        lines = polygonsToPolylines(polygon)
        self.assertTrue(lines.isValid())
        self.assertEqual(lines.featureCount(), 1)
        self.assertEqual(lines.geometryType(), 1)

        feedback = Mock(canceled=False, progress=0)
        polygons = polylinesToPolygons(
            create_vector_layer(
                "LineString", "Conversion line",
                "LINESTRING (-2 2, 2 2, 2 -2, -2 -2, -2 2)"),
            feedback)
        self.assertTrue(polygons.isValid())
        self.assertEqual(polygons.featureCount(), 1)

        projected = reprojectVectorLayer(
            polygon, QgsCoordinateReferenceSystem("EPSG:3857"))
        self.assertTrue(projected.isValid())
        self.assertEqual(projected.crs().authid(), "EPSG:3857")

    def test_assign_unique_ids_adds_and_populates_id_field(self):
        layer = create_vector_layer(
            "Polygon", "IDs",
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))",
            fields=[("name", FIELD_INT)], attributes=[7])
        feedback = Mock(canceled=False, progress=0)

        result, success = assignUniqueIds(layer, feedback, 5)

        self.assertTrue(success)
        self.assertEqual(result.fields().indexOf("id"), 1)
        feature = next(result.getFeatures())
        self.assertEqual(feature["id"], 0)

    def test_generate_unique_ids_creates_and_populates_identifier_field(self):
        layer = create_vector_layer(
            "Polygon", "Generated IDs",
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))")

        result = generateUniqueIds(layer, "id")

        self.assertIs(result, layer)
        self.assertGreaterEqual(result.fields().indexOf("id"), 0)
        self.assertEqual(next(result.getFeatures())["id"], 0)

    def test_raster_smoothing_writes_a_new_raster(self):
        with tempfile.TemporaryDirectory() as directory:
            values = np.zeros((5, 5), dtype=np.float32)
            values[2, 2] = 100
            source_path = os.path.join(directory, "source.tif")
            output_path = os.path.join(directory, "smoothed.tif")
            layer = create_raster(source_path, values)

            with patch("terra_antiqua.core.utils.TaProgressImitation") as progress:
                result = rasterSmoothing(
                    layer, "Uniform filter", 1, out_file=output_path)

            progress.return_value.start.assert_called_once_with()
            self.assertTrue(result.isValid())
            output = gdal.Open(output_path)
            smoothed = output.GetRasterBand(1).ReadAsArray()
            output = None
            self.assertLess(smoothed[2, 2], values[2, 2])
            self.assertEqual(values[2, 2], 100)
            result = None
            layer = None
            gc.collect()

    def test_masked_smoothing_preserves_pixels_outside_mask(self):
        values = np.zeros((5, 5), dtype=np.float32)
        values[2, 2] = 100
        mask = np.zeros((5, 5), dtype=np.uint8)
        mask[2, 2] = 1
        feedback = Mock(progress=0)

        smoothed = rasterSmoothingInPolygon(
            values, "Uniform filter", 1, mask_array=mask, feedback=feedback)

        self.assertNotEqual(smoothed[2, 2], values[2, 2])
        np.testing.assert_array_equal(smoothed[mask == 0], values[mask == 0])

    def test_fill_nodata_in_polygon_preserves_gaps_outside_mask(self):
        with tempfile.TemporaryDirectory() as directory:
            values = np.arange(25, dtype=np.float32).reshape((5, 5))
            values[2, 2] = -9999
            values[0, 0] = -9999
            raster = create_raster(
                os.path.join(directory, "input.tif"), values,
                geotransform=(-2, 1, 0, 2, 0, -1))
            mask = create_vector_layer(
                "Polygon", "Interpolation mask",
                "POLYGON ((-1 1, 1 1, 1 -1, -1 -1, -1 1))")
            output_path = os.path.join(directory, "filled.tif")

            result_path = fillNoDataInPolygon(raster, mask, output_path)

            output = gdal.Open(result_path)
            output_values = output.GetRasterBand(1).ReadAsArray()
            self.assertTrue(np.isfinite(output_values[2, 2]))
            self.assertTrue(np.isnan(output_values[0, 0]))
            output = None
            raster = None

    def test_vector_symbology_creates_categories_from_field_values(self):
        layer = create_vector_layer(
            "Polygon", "Categorized",
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))",
            fields=[("Category", QVariant.String)], attributes=["Coastline"])

        setVectorSymbology(layer)

        renderer = layer.renderer()
        self.assertEqual(renderer.type(), "categorizedSymbol")
        self.assertEqual(len(renderer.categories()), 1)
        self.assertEqual(renderer.categories()[0].value(), "Coastline")

    def test_raster_symbology_installs_pseudocolor_renderer(self):
        with tempfile.TemporaryDirectory() as directory:
            layer = create_raster(
                os.path.join(directory, "styled.tif"),
                np.arange(9, dtype=np.float32).reshape((3, 3)))

            setRasterSymbology(layer)

            self.assertIsInstance(
                layer.renderer(), QgsSingleBandPseudoColorRenderer)
            layer = None
            gc.collect()

    def test_refactor_fields_converts_matching_field_types(self):
        source = create_vector_layer(
            "Polygon", "Source fields",
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))",
            fields=[("id", QVariant.String), ("value", QVariant.Int)],
            attributes=["12", 8])
        target_schema = create_vector_layer(
            "Polygon", "Target schema",
            "POLYGON ((-2 2, 2 2, 2 -2, -2 -2, -2 2))",
            fields=[("id", QVariant.Int)], attributes=[1])

        result, changed_fields = refactorFields(
            source, target_schema, "Refactored")

        self.assertEqual(changed_fields, ["id"])
        self.assertEqual(result.fields().field("id").type(), QVariant.Int)
        self.assertEqual(next(result.getFeatures())["id"], 12)

    def test_overlap_check_counts_pairs_and_selected_features(self):
        layer = create_vector_layer(
            "Polygon", "Overlapping",
            "POLYGON ((0 0, 2 0, 2 2, 0 2, 0 0))")
        second = QgsFeature(layer.fields())
        second.setGeometry(QgsGeometry.fromWkt(
            "POLYGON ((1 1, 3 1, 3 3, 1 3, 1 1))"))
        layer.dataProvider().addFeature(second)
        layer.updateExtents()

        self.assertEqual(polygonOverlapCheck(layer), 2)

        layer.selectByIds([next(layer.getFeatures()).id()])
        self.assertEqual(polygonOverlapCheck(layer, selected_only=True), 0)

    def test_random_points_are_generated_inside_source_polygon(self):
        polygon = create_vector_layer(
            "Polygon", "Point source",
            "POLYGON ((-1 1, 1 1, 1 -1, -1 -1, -1 1))")
        source_geometry = next(polygon.getFeatures()).geometry()
        feedback = Mock(canceled=False, progress=0)

        with patch("terra_antiqua.core.utils.random.seed"), patch(
                "terra_antiqua.core.utils.random.random", return_value=0.5):
            points = randomPointsInPolygon(
                polygon, 1.0, 0, feedback, 10)

        self.assertGreater(points.featureCount(), 0)
        for feature in points.getFeatures():
            self.assertTrue(source_geometry.contains(feature.geometry()))

    def test_buffer_helper_returns_ring_difference(self):
        polygon = create_vector_layer(
            "Polygon", "Buffer source",
            "POLYGON ((-1 1, 1 1, 1 -1, -1 -1, -1 1))")
        feedback = Mock(canceled=False, progress=0)

        result = bufferAroundGeometries(
            polygon, 1, 4, feedback, 10)

        self.assertTrue(result.isValid())
        self.assertEqual(result.featureCount(), 1)
        self.assertGreater(
            next(result.getFeatures()).geometry().area(),
            next(polygon.getFeatures()).geometry().area())

    def test_wrapped_smoothing_keeps_subset_and_restores_masked_values(self):
        values = np.arange(12, dtype=np.float32).reshape((2, 6))
        mask = np.array([[1, 0, 1], [1, 1, 1]], dtype=np.uint8)

        def add_one(array, *args, **kwargs):
            return array + 1

        with patch("terra_antiqua.core.utils.rasterSmoothingInPolygon",
                   side_effect=add_one):
            east = smoothArrayWithWrapping(
                values, [(0, 2), (3, 6)], "E", 2, "Uniform filter", 1,
                mask)
            west = smoothArrayWithWrapping(
                values, [(0, 2), (0, 3)], "W", 2, "Uniform filter", 1,
                mask)

        east_expected = values[:, 3:6] + 1
        west_expected = values[:, 0:3] + 1
        east_expected[mask != 1] = values[:, 3:6][mask != 1]
        west_expected[mask != 1] = values[:, 0:3][mask != 1]
        np.testing.assert_array_equal(east, east_expected)
        np.testing.assert_array_equal(west, west_expected)


if __name__ == "__main__":
    unittest.main()
