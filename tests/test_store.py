import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from relay.store import WorkflowStore


class StoreTests(unittest.TestCase):
    def test_create_get_delete(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch("relay.db._data_path", Path(folder)):
                store = WorkflowStore()
                self.assertTrue(store.create("demo"))
                self.assertFalse(store.create("demo"))
                self.assertIn("start", store.get("demo").nodes)
                self.assertEqual(store.list_names(), ["demo"])
                self.assertTrue(store.delete("demo"))
                self.assertIsNone(store.get("demo"))
