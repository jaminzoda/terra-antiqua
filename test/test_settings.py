"""Tests for temporary plugin settings."""

import unittest

from test.utilities import get_qgis_app, load_plugin_package

QGIS_APP, _, _, _ = get_qgis_app()
load_plugin_package()

from terra_antiqua.core.settings import TaSettings


class TaSettingsTest(unittest.TestCase):
    def setUp(self):
        self.settings = TaSettings("TerraAntiquaTests", "TemporarySettingsTest")
        self.settings.remove("output")

    def test_temporary_values_are_stored_and_emitted(self):
        changes = []
        self.settings.tempValueChanged.connect(
            lambda key, value: changes.append((key, value)))

        self.settings.setTempValue("output", "temporary.tif")

        self.assertEqual(self.settings.temporarySettings["output"], "temporary.tif")
        self.assertEqual(changes, [("output", "temporary.tif")])
        self.assertIsNone(self.settings.value("output"))


if __name__ == "__main__":
    unittest.main()
