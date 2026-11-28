"""Tests for the checked-in translation catalog."""

import os
import unittest
import xml.etree.ElementTree as ET


class TranslationCatalogTest(unittest.TestCase):
    def test_afrikaans_catalog_contains_translated_message(self):
        catalog = os.path.abspath(os.path.join(
            os.path.dirname(__file__), os.pardir, "i18n", "af.ts"))
        root = ET.parse(catalog).getroot()
        translation = next(
            (message.findtext("translation") for message in root.findall(".//message")
             if message.findtext("source") == "Good morning"),
            None)
        self.assertEqual(translation, "Goeie more")


if __name__ == "__main__":
    unittest.main()
