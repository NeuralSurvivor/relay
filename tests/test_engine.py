import unittest

from relay.managers import WorkflowManager
from tests.helpers import make


def run(workflow, inputs=None):
    return WorkflowManager(workflow).run(inputs).nodeState


def branching(condition, join, join_edges, extra=None):
    nodes = {
        "br": ("branch", {"condition": condition, "value": "Hi"}),
        "up": ("text_transform", {"mode": "upper"}),
        "low": ("text_transform", {}),
        "join": join,
        **(extra or {}),
    }
    edges = ["br.true up.text", "br.false low.text", *join_edges]
    return make(nodes, edges)


MERGE = ("merge", {})
MERGE_EDGES = ["up.result join.a", "low.result join.b"]


class BranchTests(unittest.TestCase):
    def test_merge_rejoins_either_side(self):
        for condition, expected in (("yes", "HI"), ("no", "hi")):
            with self.subTest(condition=condition):
                state = run(branching(condition, MERGE, MERGE_EDGES))
                self.assertEqual(state["join"].status.value, "done")
                self.assertEqual(state["join"].outputPortState["value"].value, expected)

    def test_node_after_merge_runs(self):
        workflow = branching("yes", MERGE, MERGE_EDGES, {"out": ("log", {})})
        workflow.edges.append(
            workflow.edges[0].model_copy(
                update={
                    "source_node": "join",
                    "source_port": "value",
                    "target_node": "out",
                    "target_port": "value",
                }
            )
        )
        self.assertEqual(run(workflow)["out"].status.value, "done")

    def test_concat_needing_both_sides_is_skipped_with_reason(self):
        edges = ["up.result join.a", "low.result join.b"]
        state = run(branching("yes", ("concat", {}), edges))
        self.assertEqual(state["join"].status.value, "skipped")
        self.assertEqual(state["join"].skip_reason, "a branch was not taken")

    def test_set_value_fills_in_for_side_not_taken(self):
        join = ("concat", {"b": "!"})
        state = run(branching("yes", join, ["up.result join.a", "low.result join.b"]))
        self.assertEqual(state["join"].outputPortState["result"].value, "HI!")

    def test_untaken_side_is_skipped(self):
        state = run(branching("yes", MERGE, MERGE_EDGES))
        self.assertEqual(state["low"].status.value, "skipped")

    def test_merge_skipped_when_whole_branch_skipped(self):
        nodes = {
            "outer": ("branch", {"condition": "no", "value": "x"}),
            "inner": ("branch", {"condition": "yes"}),
            "join": MERGE,
        }
        edges = ["outer.true inner.value", "inner.true join.a", "inner.false join.b"]
        self.assertEqual(run(make(nodes, edges))["join"].status.value, "skipped")


class FailureTests(unittest.TestCase):
    def test_failure_blocks_a_join(self):
        nodes = {
            "bad": ("json_parse", {"text": "{"}),
            "ok": ("constant", {"value": "1"}),
            "join": MERGE,
            "after": ("log", {}),
        }
        edges = ["bad.data join.a", "ok.value join.b", "join.value after.value"]
        state = run(make(nodes, edges))
        self.assertEqual(state["bad"].status.value, "failed")
        self.assertEqual(state["join"].status.value, "skipped")
        self.assertEqual(state["after"].status.value, "skipped")
        self.assertEqual(state["ok"].status.value, "done")


class ExecutionTests(unittest.TestCase):
    def test_runs_in_dependency_order_not_insertion_order(self):
        nodes = {
            "second": ("math", {"b": "1"}),
            "first": ("math", {"a": "2", "b": "3"}),
        }
        state = run(make(nodes, ["first.result second.a"]))
        self.assertEqual(state["second"].outputPortState["result"].value, 6)

    def test_start_params_become_outputs(self):
        workflow = make({"t": ("text_transform", {"mode": "upper"})})
        from relay.builder import Builder

        builder = Builder(workflow)
        builder.add_param("start", "params", '["name"]')
        builder.add_edge("start", "name", "t", "text")
        state = run(workflow, {"name": "ann"})
        self.assertEqual(state["t"].outputPortState["result"].value, "ANN")
