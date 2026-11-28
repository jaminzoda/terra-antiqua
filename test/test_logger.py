"""Tests for QGIS feedback logging and progress signals."""

import unittest
from unittest.mock import Mock

from qgis.PyQt.QtWidgets import QTextBrowser

from test.utilities import get_qgis_app, load_plugin_package

QGIS_APP, _, _, _ = get_qgis_app()
load_plugin_package()

from terra_antiqua.core.logger import TaFeedback, TaLogStream


class FeedbackTests(unittest.TestCase):
    def test_feedback_emits_logs_and_suppresses_info_after_cancel(self):
        dialog = Mock()
        dialog.alg_name = "FeedbackUnitTest"
        dialog.logBrowser = QTextBrowser()
        dialog.setProgressValue = Mock()
        feedback = TaFeedback(dialog)
        messages = []
        stream = TaLogStream.stdout()
        stream.messageWritten.connect(messages.append)

        feedback.info("visible message")
        feedback.setCanceled(True)
        feedback.info("suppressed message")
        feedback.warning("warning remains visible")

        self.assertTrue(any("visible message" in msg for msg in messages))
        self.assertFalse(any("suppressed message" in msg for msg in messages))
        self.assertTrue(any("warning remains visible" in msg
                            for msg in messages))

    def test_progress_property_emits_values_and_cancel_resets_progress(self):
        dialog = Mock()
        dialog.alg_name = "FeedbackProgressUnitTest"
        dialog.logBrowser = QTextBrowser()
        dialog.setProgressValue = Mock()
        feedback = TaFeedback(dialog)

        feedback.progress = 35

        self.assertEqual(feedback.progress, 35)
        self.assertTrue(dialog.setProgressValue.called)

        feedback.setCanceled(True)

        self.assertTrue(feedback.canceled)
        self.assertEqual(feedback.progress, 0)


if __name__ == "__main__":
    unittest.main()
