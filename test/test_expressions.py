"""Tests for safe evaluation of user-entered raster expressions."""

import unittest

import numpy as np

from core.expressions import ExpressionError, evaluate


class ExpressionEvaluationTest(unittest.TestCase):
    def test_array_math_and_numpy_functions(self):
        elevation = np.array([-4.0, 0.0, 9.0])

        result = evaluate("sqrt(abs(H)) + 1", {"H": elevation})

        np.testing.assert_array_equal(result, np.array([3.0, 1.0, 4.0]))

    def test_comparisons_and_array_indexing(self):
        elevation = np.array([-2, 0, 3, 5])

        result = evaluate("H[H > 0]", {"H": elevation})

        np.testing.assert_array_equal(result, np.array([3, 5]))

    def test_boolean_operators_short_circuit(self):
        self.assertIs(evaluate("False and unavailable", {}), False)
        self.assertIs(evaluate("True or unavailable", {}), True)

    def test_unknown_name_is_reported(self):
        with self.assertRaisesRegex(NameError, "missing"):
            evaluate("missing + 1", {})

    def test_private_and_file_access_are_rejected(self):
        with self.assertRaises(ExpressionError):
            evaluate("__import__('os')", {})
        with self.assertRaises(ExpressionError):
            evaluate("np.load('file.npy')", {})


if __name__ == "__main__":
    unittest.main()
