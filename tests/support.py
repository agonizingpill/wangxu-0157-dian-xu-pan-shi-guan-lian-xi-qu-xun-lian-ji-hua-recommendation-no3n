"""Temporary database setup and structural assertions for service tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app import seed


def contains(test, actual, expected):
    if isinstance(expected, dict):
        test.assertIsInstance(actual, dict)
        test.assertTrue(expected.keys() <= actual.keys(), actual)
        for field, value in expected.items():
            with test.subTest(field=field):
                contains(test, actual[field], value)
    elif isinstance(expected, list):
        test.assertIsInstance(actual, list)
        test.assertEqual(len(actual), len(expected), actual)
        for index, (item, wanted) in enumerate(zip(actual, expected)):
            with test.subTest(index=index):
                contains(test, item, wanted)
    else:
        test.assertEqual(actual, expected)


class ServiceCase(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix="service-tests-")
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "case.sqlite3"
        seed(self.database)
