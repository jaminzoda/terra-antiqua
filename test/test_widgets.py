"""Tests for reusable plugin widgets."""

import unittest
from qgis.core import QgsProject

from test.utilities import get_qgis_app, load_plugin_package

QGIS_APP, _, _, _ = get_qgis_app()
load_plugin_package()

from qgis.PyQt.QtWidgets import QWidget
from terra_antiqua.gui.widgets import (
    TaCheckBox,
    TaColorSchemeWidget,
    TaSpinBox,
    TaTableWidget,
    TaVectorLayerComboBox,
)
from test.gis_fixtures import create_vector_layer


class TaTableWidgetTest(unittest.TestCase):
    def setUp(self):
        self.table = TaTableWidget()
        self.table.setColumnCount(1)
        self.table.setRowCount(3)
        self.row_widgets = [QWidget() for _ in range(3)]
        for row, widget in enumerate(self.row_widgets):
            self.table.setCellWidget(row, 0, widget)

    def tearDown(self):
        self.table.deleteLater()

    def test_move_row_up_preserves_widget_order(self):
        self.table.setCurrentCell(1, 0)

        self.table.moveRowUp()

        self.assertIs(self.table.cellWidget(0, 0), self.row_widgets[1])
        self.assertIs(self.table.cellWidget(1, 0), self.row_widgets[0])

    def test_move_row_down_preserves_widget_order(self):
        self.table.setCurrentCell(1, 0)

        self.table.moveRowDown()

        self.assertIs(self.table.cellWidget(1, 0), self.row_widgets[2])
        self.assertIs(self.table.cellWidget(2, 0), self.row_widgets[1])


class WidgetBehaviorTests(unittest.TestCase):
    def setUp(self):
        self.project = QgsProject.instance()
        self.project.clear()

    def tearDown(self):
        self.project.clear()

    def test_checkbox_controls_registered_widgets_in_both_modes(self):
        checkbox = TaCheckBox("Enable")
        dependent = QWidget()
        checkbox.registerEnabledWidgets([dependent])

        self.assertFalse(dependent.isEnabled())
        checkbox.setChecked(True)
        self.assertTrue(dependent.isEnabled())
        checkbox.setChecked(False)
        self.assertFalse(dependent.isEnabled())

        checkbox.registerEnabledWidgets([dependent], natural=True)
        self.assertTrue(dependent.isEnabled())
        checkbox.setChecked(True)
        self.assertFalse(dependent.isEnabled())
        checkbox.deleteLater()
        dependent.deleteLater()

    def test_linked_selection_checkbox_tracks_selected_features(self):
        layer = create_vector_layer(
            "Polygon", "Selectable",
            "POLYGON ((0 0, 1 0, 1 1, 0 1, 0 0))")
        self.project.addMapLayer(layer)
        selector = TaVectorLayerComboBox()
        checkbox = TaCheckBox("Selected features only")
        checkbox.registerLinkedWidget(selector.getMainWidget())
        selector.setCurrentLayer(layer)

        self.assertFalse(checkbox.isEnabled())
        layer.selectAll()
        checkbox.setSelfEnabled(layer)
        self.assertTrue(checkbox.isEnabled())
        layer.removeSelection()
        checkbox.setSelfEnabled(layer)
        self.assertFalse(checkbox.isEnabled())
        selector.deleteLater()
        checkbox.deleteLater()

    def test_spinbox_applies_range_and_value(self):
        spinbox = TaSpinBox()

        spinbox.setAllowedValueRange(-10, 20)
        spinbox.setValue(15)

        self.assertEqual(spinbox.spinBox.minimum(), -10)
        self.assertEqual(spinbox.spinBox.maximum(), 20)
        self.assertEqual(spinbox.spinBox.value(), 15)
        spinbox.deleteLater()

    def test_color_scheme_widget_loads_and_selects_default_scheme(self):
        widget = TaColorSchemeWidget()

        self.assertGreater(widget.count(), 0)
        self.assertIn("Terra Antiqua color scheme",
                      widget.color_scheme_names)
        self.assertEqual(widget.currentText(),
                         "Terra Antiqua color scheme")
        widget.deleteLater()


if __name__ == "__main__":
    unittest.main()
