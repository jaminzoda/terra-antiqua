"""Tests for plugin icons and the QGIS compatibility layer."""

import os
import unittest

from test.utilities import get_qgis_app

QGIS_APP, _, _, _ = get_qgis_app()

from qgis.PyQt.QtGui import QIcon

from core.compat import icon_path


class PluginResourcesTest(unittest.TestCase):
    """Test that plugin icons are available as files, not Qt5-only resources."""

    def test_icon_path_resolves_to_existing_resource(self):
        path = icon_path("compile_tb_icon.png")
        self.assertTrue(os.path.isfile(path))
        self.assertFalse(QIcon(path).isNull())

    def test_missing_icon_path_is_still_under_resources(self):
        path = icon_path("not-a-plugin-icon.png")
        self.assertEqual(os.path.dirname(path), os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "resources"))


if __name__ == "__main__":
    unittest.main()
