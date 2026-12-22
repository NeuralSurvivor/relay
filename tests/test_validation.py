import unittest

from relay.builder import Builder
from relay.models.workflow import Edge
from relay.validation import verify
from tests.helpers import make


def chain():
    return make(
        {"a": ("constant", {"value": "1"}), "b": ("log", {}), "c": ("log", {})},
        ["a.value b.value", "b.value c.value"],
    )


def edge(source, target):
    s, sp = source.split(".")
    t, tp = target.split(".")
    return Edge(id="x", source_node=s, source_port=sp, target_node=t, target_port=tp)


class BuilderTests(unittest.TestCase):
    def assert_rejected(self, expected, *args):
        workflow = chain()
        errors = Builder(workflow).add_edge(*args)
        self.assertIn(expected, " ".join(errors))
        self.assertEqual(len(workflow.edges), 2)

    def test_rejects_bad_edges(self):
        self.assert_rejected("does not exist", "nope", "value", "b", "label")
        self.assert_rejected("no output port", "a", "nope", "b", "label")
        self.assert_rejected("no input port", "a", "value", "b", "nope")
        self.assert_rejected("already connected", "a", "value", "c", "value")
        self.assert_rejected("start node", "a", "value", "start", "data")
        self.assert_rejected("cycle", "c", "value", "b", "label")


class VerifyTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(verify(chain()), [])

    def test_reports_cycle_and_duplicate_from_saved_data(self):
        workflow = chain()
        workflow.edges.append(edge("c.value", "b.label"))
        workflow.edges.append(edge("a.value", "c.value"))
        text = " ".join(verify(workflow))
        self.assertIn("cycle", text)
        self.assertIn("already connected", text)

    def test_missing_required_and_start(self):
        workflow = make({"m": ("math", {})})
        del workflow.nodes["start"]
        text = " ".join(verify(workflow))
        self.assertIn("exactly one start", text)
        self.assertIn("m requires a", text)
