"""Tests for plugin GUI registration and cleanup."""

import unittest
from unittest.mock import patch

from qgis.PyQt.QtWidgets import QMainWindow
from qgis.core import QgsProject

from test.utilities import get_qgis_app, load_plugin_package

QGIS_APP, CANVAS, _, _ = get_qgis_app()
load_plugin_package()

from terra_antiqua.core.terra_antiqua import TerraAntiqua


class PluginInterfaceStub:
    def __init__(self):
        self.window = QMainWindow()
        self.added_menu_actions = []
        self.removed_menu_actions = []
        self.removed_toolbar_actions = []

    def mapCanvas(self):
        return CANVAS

    def mainWindow(self):
        return self.window

    def addToolBar(self, name):
        return self.window.addToolBar(name)

    def addPluginToMenu(self, menu, action):
        self.added_menu_actions.append((menu, action))

    def removePluginMenu(self, menu, action):
        self.removed_menu_actions.append((menu, action))

    def removeToolBarIcon(self, action):
        self.removed_toolbar_actions.append(action)


class PluginLifecycleTests(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().clear()
        self.iface = PluginInterfaceStub()
        self.plugin = TerraAntiqua(self.iface)
        self.previous_remove_artefacts_checked = (
            self.plugin.settings.removeArtefactsChecked)

    def tearDown(self):
        self.plugin.unload()
        self.plugin.settings.removeArtefactsChecked = (
            self.previous_remove_artefacts_checked)
        self.iface.window.close()

    def test_init_gui_registers_actions_and_unload_removes_them(self):
        self.plugin.initGui()

        self.assertEqual(len(self.plugin.actions), 7)
        self.assertEqual(len(self.iface.added_menu_actions), 7)
        self.assertEqual(len(self.plugin.ta_toolBar.actions()), 7)
        remove_action = next(
            action for action in self.plugin.actions
            if action.text() == "Remove Artefacts")
        self.assertTrue(remove_action.isCheckable())
        self.assertTrue(remove_action.icon().isNull() is False)

        self.plugin.unload()

        self.assertEqual(len(self.iface.removed_menu_actions), 7)
        self.assertEqual(len(self.iface.removed_toolbar_actions), 7)
        self.assertEqual(self.plugin.ta_toolBar.actions(), [])

    def test_first_start_setting_updates_plugin_state(self):
        self.plugin.first_start = True

        self.plugin.updatePluginSettings("first_start", False)
        self.plugin.updatePluginSettings("unrelated", True)

        self.assertFalse(self.plugin.first_start)

    def test_algorithm_actions_initialize_their_matching_provider(self):
        callbacks = (
            "initCompileTopoBathy",
            "initSetPaleoShorelines",
            "initModifyTopoBathy",
            "initCreateTopoBathy",
            "initPrepareMasks",
            "initStandardProcessing",
        )

        with patch(
                "terra_antiqua.core.terra_antiqua.TaAlgorithmProvider") as provider:
            for callback in callbacks:
                with self.subTest(callback=callback):
                    provider.reset_mock()
                    getattr(self.plugin, callback)()
                    provider.assert_called_once()
                    provider.return_value.load.assert_called_once_with()

    def test_remove_artefacts_action_initializes_interactive_provider(self):
        self.plugin.settings.removeArtefactsChecked = False
        with patch(
                "terra_antiqua.core.terra_antiqua.TaRemoveArtefactsAlgProvider") as provider:
            self.plugin.initRemoveArtefacts()

        self.assertTrue(self.plugin.settings.removeArtefactsChecked)
        provider.assert_called_once()
        provider.return_value.initiate.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
