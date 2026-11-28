"""Small QGIS data fixtures shared by integration tests."""

import numpy as np
from osgeo import gdal
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsFeature,
    QgsField,
    QgsGeometry,
    QgsRasterLayer,
    QgsVectorLayer,
)


def create_raster(path, values, crs="EPSG:4326",
                  geotransform=(-5, 1, 0, 5, 0, -1), no_data=-9999):
    """Create a small GeoTIFF and return it as a valid QGIS raster layer."""
    values = np.asarray(values, dtype=np.float32)
    dataset = gdal.GetDriverByName("GTiff").Create(
        path, values.shape[1], values.shape[0], 1, gdal.GDT_Float32)
    dataset.SetGeoTransform(geotransform)
    dataset.SetProjection(QgsCoordinateReferenceSystem(crs).toWkt())
    band = dataset.GetRasterBand(1)
    band.SetNoDataValue(no_data)
    band.WriteArray(values)
    band.FlushCache()
    dataset = None

    layer = QgsRasterLayer(path, "Test raster", "gdal")
    if not layer.isValid():
        raise AssertionError("The test raster could not be opened by QGIS.")
    return layer


def create_vector_layer(geometry_type, name, wkt, fields=(), attributes=(),
                        crs="EPSG:4326"):
    """Create a one-feature in-memory vector layer."""
    layer = QgsVectorLayer(
        "{}?crs={}".format(geometry_type, crs), name, "memory")
    if not layer.isValid():
        raise AssertionError("Could not create the test vector layer.")

    provider = layer.dataProvider()
    provider.addAttributes([QgsField(field_name, field_type)
                            for field_name, field_type in fields])
    layer.updateFields()

    feature = QgsFeature(layer.fields())
    feature.setGeometry(QgsGeometry.fromWkt(wkt))
    feature.setAttributes(list(attributes))
    provider.addFeature(feature)
    layer.updateExtents()
    if layer.featureCount() != 1:
        raise AssertionError("Could not add the test feature.")
    return layer
