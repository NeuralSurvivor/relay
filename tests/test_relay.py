import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from relay.repl import BuildShell
from relay.store import WorkflowStore
from relay.utils import parse_value


class ParseValueTest(unittest.TestCase):
    def test_types(self):
        cases = [
            ("12", "number", 12),
            ("no", "boolean", False),
            ('{"a": [1, 2]}', "object", {"a": [1, 2]}),
            ('\'["x", "y"]\'', "list", ["x", "y"]),
            ("{name}!", "string", "{name}!"),
            ('", "', "string", ", "),
            ("5", "any", 5),
            ('"5"', "any", "5"),
            ("hello world", "any", "hello world"),
        ]
        for raw, type_, expected in cases:
            with self.subTest(raw=raw, type=type_):
                self.assertEqual(parse_value(raw, type_), expected)

    def test_rejects(self):
        for raw, type_ in [
            ("abc", "number"),
            ("nan", "number"),
            ("[1]", "object"),
            ("{}", "list"),
            ("{bad", "any"),
        ]:
            with self.subTest(raw=raw, type=type_), self.assertRaises(ValueError):
                parse_value(raw, type_)


class BuildAndRunTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = patch("relay.db._data_path", Path(tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.store = WorkflowStore()

    def shell(self, *lines):
        out = io.StringIO()
        with redirect_stdout(out):
            shell = BuildShell(self.store, "demo")
            for line in lines:
                shell.handle(line)
        return out.getvalue()

    def test_build_save_and_run(self):
        self.assertTrue(self.store.create("demo"))
        self.assertFalse(self.store.create("demo"))
        self.shell(
            'set start params ["x"]',
            "add double math",
            "set double b 2",
            "set double operation multiply",
            "connect start.x double.a",
        )
        self.assertIn("a <- start.x", self.shell("graph"))
        # A new shell reloads from the database.
        self.assertIn("result = 42", self.shell('run {"x": 21}'))
        self.assertTrue(self.store.delete("demo"))
        self.assertEqual(self.store.list_names(), [])

    def test_bad_value_is_not_saved(self):
        self.store.create("demo")
        output = self.shell("add t template", "set t variables [1]")
        self.assertIn("Invalid value", output)
        self.assertEqual(self.store.get("demo").nodes["t"].config["variables"], {})


if __name__ == "__main__":
    unittest.main()
