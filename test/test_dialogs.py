"""Tests for the plugin's dialogs."""

import unittest
from unittest.mock import patch

import numpy as np
from qgis.core import QgsProject

from test.utilities import get_qgis_app, load_plugin_package

QGIS_APP, _, _, _ = get_qgis_app()
load_plugin_package()

from qgis.PyQt.QtWidgets import QDialog
from terra_antiqua.gui.compile_tb_dlg import TaCompileTopoBathyDlg
from terra_antiqua.gui.create_tb_dlg import TaCreateTopoBathyDlg
from terra_antiqua.gui.modify_tb_dlg import TaModifyTopoBathyDlg
from terra_antiqua.gui.prepare_masks_dlg import TaPrepareMasksDlg
from terra_antiqua.gui.remove_arts_dlg import TaRemoveArtefactsDlg
from terra_antiqua.gui.set_pls_dlg import TaSetPaleoshorelinesDlg
from terra_antiqua.gui.standard_proc_dlg import TaStandardProcessingDlg
from terra_antiqua.gui.widgets import TaCheckBox
from test.gis_fixtures import create_raster, create_vector_layer


class CompileTopoBathyDialogTest(unittest.TestCase):
    """Test the compile topo/bathymetry dialog and its table controls."""

    def setUp(self):
        self.dialog = TaCompileTopoBathyDlg()

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()

    def test_dialog_is_a_qdialog_with_parameters(self):
        self.assertIsInstance(self.dialog, QDialog)
        self.assertEqual(self.dialog.tableWidget.rowCount(), 1)
        self.assertEqual(self.dialog.tableWidget.columnCount(), 2)

    def test_add_and_remove_input_row(self):
        self.dialog.addRow(self.dialog.tableWidget.rowCount())
        self.assertEqual(self.dialog.tableWidget.rowCount(), 2)

        self.dialog.tableWidget.selectRow(1)
        self.dialog.removeRow()
        self.assertEqual(self.dialog.tableWidget.rowCount(), 1)

    def test_selecting_and_clearing_mask_adds_and_removes_mask_column(self):
        project = QgsProject.instance()
        project.clear()
        mask = create_vector_layer(
            "Polygon", "Mask",
            "POLYGON ((0 0, 1 0, 1 1, 0 1, 0 0))")
        project.addMapLayer(mask)

        self.assertEqual(self.dialog.tableWidget.columnCount(), 2)
        self.dialog.onLayerChange(mask)
        self.assertEqual(self.dialog.tableWidget.columnCount(), 3)
        mask_checkbox = self.dialog.tableWidget.cellWidget(0, 2).findChild(
            TaCheckBox)
        self.assertIsNotNone(mask_checkbox)
        self.assertEqual(mask_checkbox.objectName(), "apply_mask_checkbox")
        self.dialog.onLayerChange(None)
        self.assertEqual(self.dialog.tableWidget.columnCount(), 2)
        project.clear()

    def test_run_cancel_and_finish_update_dialog_state(self):
        started = []
        canceled = []
        self.dialog.is_run.connect(started.append)
        self.dialog.cancelled.connect(canceled.append)

        self.dialog.runEvent()

        self.assertEqual(started, [True])
        self.assertTrue(self.dialog.RUNNING)

        self.dialog.cancelEvent()
        self.assertEqual(canceled, [True])
        self.assertFalse(self.dialog.RUNNING)
        self.assertTrue(self.dialog.isCanceled())

        self.dialog.finishEvent()
        self.assertEqual(self.dialog.warnLabel.text(), "Done!")


class OtherDialogTests(unittest.TestCase):
    def setUp(self):
        self.project = QgsProject.instance()
        self.project.clear()
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:
            dialog.close()
            dialog.deleteLater()
        self.project.clear()

    def _dialog(self, dialog_class):
        dialog = dialog_class()
        self.dialogs.append(dialog)
        return dialog

    def test_modify_dialog_switches_parameter_variants(self):
        dialog = self._dialog(TaModifyTopoBathyDlg)

        self.assertFalse(dialog.formulaField.isHidden())
        self.assertTrue(dialog.newMinValueSpin.isHidden())

        dialog.modificationModeComboBox.setCurrentIndex(1)

        self.assertTrue(dialog.formulaField.isHidden())
        self.assertFalse(dialog.newMinValueSpin.isHidden())
        self.assertFalse(dialog.newMaxValueSpin.isHidden())

    def test_modify_formula_validation_reports_invalid_expression(self):
        dialog = self._dialog(TaModifyTopoBathyDlg)
        dialog.formulaField.lineEdit.setValue("H +")

        with patch.object(dialog.msgBar, "pushWarning") as warning:
            with patch("terra_antiqua.gui.modify_tb_dlg.random.random",
                       return_value=np.array([1.0])):
                dialog.formulaValidation()

        warning.assert_called_once()

    def test_remove_artefacts_comparison_updates_expression_template(self):
        dialog = self._dialog(TaRemoveArtefactsDlg)
        expected = ["H>", "H<", "H==", "(H> )&(H< )"]

        for index, expression in enumerate(expected):
            dialog.comparisonTypeBox.setCurrentIndex(index)
            self.assertEqual(dialog.exprLineEdit.lineEdit.value(), expression)

    def test_mandatory_layer_checks_require_both_input_layers(self):
        dialog = self._dialog(TaSetPaleoshorelinesDlg)
        raster_path = self._temporary_raster_path()
        raster = create_raster(raster_path, np.ones((2, 2), dtype=np.float32))
        vector = create_vector_layer(
            "Polygon", "Masks", "POLYGON ((0 0, 1 0, 1 1, 0 1, 0 0))")
        self.project.addMapLayer(raster)
        self.project.addMapLayer(vector)

        dialog.baseTopoBox.setLayer(None)
        dialog.masksBox.setLayer(None)
        self.assertFalse(dialog.checkMandatoryParameters())
        dialog.baseTopoBox.setLayer(raster)
        self.assertFalse(dialog.checkMandatoryParameters())
        dialog.masksBox.setLayer(vector)
        self.assertTrue(dialog.checkMandatoryParameters())

    def test_paleoshoreline_modes_enable_the_correct_parameters(self):
        dialog = self._dialog(TaSetPaleoshorelinesDlg)

        self.assertTrue(dialog.interpolateCheckBox.isChecked())
        self.assertFalse(dialog.rescaleCheckBox.isChecked())
        self.assertFalse(dialog.maxElevSpinBox.isEnabled())
        self.assertFalse(dialog.maxDepthSpinBox.isEnabled())

        dialog.rescaleCheckBox.setChecked(True)
        self.assertFalse(dialog.interpolateCheckBox.isChecked())
        self.assertTrue(dialog.maxElevSpinBox.isEnabled())
        self.assertTrue(dialog.maxDepthSpinBox.isEnabled())

        dialog.rescaleCheckBox.setChecked(False)
        self.assertTrue(dialog.interpolateCheckBox.isChecked())
        self.assertFalse(dialog.maxElevSpinBox.isEnabled())

    def test_standard_processing_switches_variant_widgets_and_mandatory_inputs(self):
        dialog = self._dialog(TaStandardProcessingDlg)
        raster_path = self._temporary_raster_path()
        base_raster = create_raster(
            raster_path, np.ones((2, 2), dtype=np.float32))
        copy_raster = create_raster(
            self._temporary_raster_path("copy.tif"),
            np.ones((2, 2), dtype=np.float32))
        masks = create_vector_layer(
            "Polygon", "Masks", "POLYGON ((0 0, 1 0, 1 1, 0 1, 0 0))")
        self.project.addMapLayer(base_raster)
        self.project.addMapLayer(copy_raster)
        self.project.addMapLayer(masks)
        dialog.baseTopoBox.setLayer(base_raster)
        dialog.copyFromRasterBox.setLayer(None)
        dialog.copyFromMaskBox.setLayer(None)

        self.assertTrue(dialog.copyFromRasterBox.parentWidget().isHidden())
        self.assertTrue(dialog.checkMandatoryParameters())

        dialog.processingTypeBox.setCurrentText("Copy/Paste raster")
        self.assertFalse(dialog.copyFromRasterBox.parentWidget().isHidden())
        self.assertFalse(dialog.checkMandatoryParameters())
        dialog.copyFromRasterBox.setLayer(copy_raster)
        self.assertFalse(dialog.checkMandatoryParameters())
        dialog.copyFromMaskBox.setLayer(masks)
        self.assertTrue(dialog.checkMandatoryParameters())

        dialog.processingTypeBox.setCurrentText("Smooth raster")
        self.assertFalse(dialog.smoothInPolygonCheckBox.isHidden())
        self.assertTrue(dialog.copyFromRasterBox.parentWidget().isHidden())

    def test_prepare_masks_adds_and_removes_table_rows(self):
        dialog = self._dialog(TaPrepareMasksDlg)

        dialog.addRow(1)
        self.assertEqual(dialog.tableWidget.rowCount(), 2)

        dialog.tableWidget.selectRow(1)
        dialog.removeRow()
        self.assertEqual(dialog.tableWidget.rowCount(), 1)

    def test_create_dialog_switches_sea_and_mountain_parameters(self):
        dialog = self._dialog(TaCreateTopoBathyDlg)

        self.assertFalse(dialog.maxDepth.isHidden())
        self.assertTrue(dialog.maxElev.isHidden())

        dialog.featureTypeBox.setCurrentText("Mountain range")

        self.assertTrue(dialog.maxDepth.isHidden())
        self.assertFalse(dialog.maxElev.isHidden())
        self.assertFalse(dialog.minElev.isHidden())

    def _temporary_raster_path(self, name="base.tif"):
        import os
        import tempfile

        if not hasattr(self, "raster_dir"):
            self.raster_dir = tempfile.TemporaryDirectory()
            self.addCleanup(self.raster_dir.cleanup)
        return os.path.join(self.raster_dir.name, name)


if __name__ == "__main__":
    unittest.main()
