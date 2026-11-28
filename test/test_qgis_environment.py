#Copyright (C) 2021 by Jovid Aminov, Diego Ruiz, Guillaume Dupont-Nivet
# Terra Antiqua is a plugin for the software QGis that deals with the reconstruction of paleogeography.
#Full copyright notice in file: terra_antiqua.py

# coding=utf-8
"""Tests for QGIS functionality.


.. note:: This program is free software; you can redistribute it and/or modify
     it under the terms of the GNU General Public License as published by
     the Free Software Foundation; either version 2 of the License, or
     (at your option) any later version.

"""
__author__ = 'tim@linfiniti.com'
__date__ = '20/01/2011'
__copyright__ = ('Copyright 2012, Australia Indonesia Facility for '
                 'Disaster Reduction')

import os
import unittest
from qgis.core import (
    Qgis,
    QgsProject,
    QgsProviderRegistry,
    QgsCoordinateReferenceSystem,
    QgsRasterLayer)

from .utilities import get_qgis_app
QGIS_APP, CANVAS, IFACE, _ = get_qgis_app()


class QGISTest(unittest.TestCase):
    """Test the QGIS Environment"""

    def test_qgis_environment(self):
        """QGIS environment has the expected providers"""

        r = QgsProviderRegistry.instance()
        self.assertIn('gdal', r.providerList())
        self.assertIn('ogr', r.providerList())
        version_int = getattr(Qgis, 'QGIS_VERSION_INT', None) or Qgis.versionInt()
        self.assertGreaterEqual(version_int, 31000)

    def test_projection(self):
        """Test CRS construction and raster CRS access with current APIs."""
        crs = QgsCoordinateReferenceSystem('EPSG:4326')
        self.assertTrue(crs.isValid())
        self.assertEqual(crs.authid(), 'EPSG:4326')

        path = os.path.join(os.path.dirname(__file__), 'tenbytenraster.asc')
        layer = QgsRasterLayer(path, 'TestRaster')
        self.assertTrue(layer.isValid())
        self.assertTrue(layer.crs().isValid())
        self.assertTrue(layer.crs().isGeographic())

    def test_test_interface_tracks_project_layers(self):
        project = QgsProject.instance()
        project.clear()
        layer = QgsRasterLayer(
            os.path.join(os.path.dirname(__file__), 'tenbytenraster.asc'),
            'InterfaceTestRaster')
        self.assertTrue(layer.isValid())

        project.addMapLayer(layer)
        self.assertIn(layer, CANVAS.layers())
        self.assertIs(IFACE.activeLayer(), layer)

        project.clear()
        self.assertEqual(CANVAS.layers(), [])

if __name__ == '__main__':
    unittest.main()
