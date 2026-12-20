import unittest

from relay.constant import NodeStatus
from relay.managers import NodeManager, WorkflowManager
from relay.models.workflow import Edge, Workflow
from relay.nodes import NODE_REGISTRY, _http_request, _template


def make_node(node_id, ntype, **config):
    node = NodeManager(NODE_REGISTRY[ntype]).create_node(node_id)
    node.config.update(config)
    return node


def make_workflow(nodes, edges):
    wf = Workflow(id="wf", name="test", description="")
    for n in nodes:
        wf.nodes[n.id] = n
    for i, (src, sp, tgt, tp) in enumerate(edges):
        wf.edges.append(
            Edge(id=f"e{i}", source_node=src, source_port=sp, target_node=tgt, target_port=tp)
        )
    return wf


def out(state, node_id, port):
    return state.nodeState[node_id].outputPortState[port].value


class WorkflowRunTests(unittest.TestCase):
    def test_start_math_log(self):
        wf = make_workflow(
            [
                make_node("s", "start", params=["x", "y"]),
                make_node("m", "math"),
                make_node("l", "log"),
            ],
            [("s", "x", "m", "a"), ("s", "y", "m", "b"), ("m", "result", "l", "value")],
        )
        state = WorkflowManager(wf).run({"x": 2, "y": "3"})  # "3" is cast to a number
        self.assertEqual(out(state, "m", "result"), 5)
        self.assertEqual(out(state, "l", "value"), 5)
        self.assertTrue(all(n.status == NodeStatus.DONE for n in state.nodeState.values()))

    def test_start_data_port_and_any_node_id(self):
        wf = make_workflow(
            [make_node("begin", "start"), make_node("g", "get_value", path="a.b")],
            [("begin", "data", "g", "data")],
        )
        state = WorkflowManager(wf).run({"a": {"b": 42}})
        self.assertEqual(out(state, "g", "value"), 42)

    def test_workflow_definition_not_mutated(self):
        wf = make_workflow([make_node("s", "start")], [])
        WorkflowManager(wf).run({"x": 1})
        self.assertNotIn("data", wf.nodes["s"].config)

    def test_failure_skips_downstream_only(self):
        wf = make_workflow(
            [
                make_node("s", "start", params=["x", "y"]),
                make_node("m", "math", operation="divide"),
                make_node("l", "log"),
            ],
            [("s", "x", "m", "a"), ("s", "y", "m", "b"), ("m", "result", "l", "value")],
        )
        mgr = WorkflowManager(wf)
        for _ in range(2):  # twice: dependency lists must not be corrupted
            state = mgr.run({"x": 1, "y": 0})
            self.assertEqual(state.nodeState["s"].status, NodeStatus.DONE)
            self.assertEqual(state.nodeState["m"].status, NodeStatus.FAILED)
            self.assertIn("ZeroDivisionError", state.nodeState["m"].error)
            self.assertEqual(state.nodeState["l"].status, NodeStatus.SKIPPED)

    def test_missing_required_input_fails_node(self):
        wf = make_workflow(
            [make_node("s", "start", params=["x"]), make_node("m", "math")],
            [("s", "x", "m", "a")],
        )
        state = WorkflowManager(wf).run({"x": 1})
        self.assertEqual(state.nodeState["m"].status, NodeStatus.FAILED)
        self.assertIn("Missing required input", state.nodeState["m"].error)

    def test_branch_skips_inactive_side(self):
        wf = make_workflow(
            [
                make_node("s", "start", params=["n"]),
                make_node("c", "compare", operator=">", b=3),
                make_node("br", "branch"),
                make_node("yes", "log", label="yes"),
                make_node("no", "log", label="no"),
            ],
            [
                ("s", "n", "c", "a"),
                ("c", "result", "br", "condition"),
                ("s", "n", "br", "value"),
                ("br", "true", "yes", "value"),
                ("br", "false", "no", "value"),
            ],
        )
        state = WorkflowManager(wf).run({"n": 5})
        self.assertEqual(state.nodeState["yes"].status, NodeStatus.DONE)
        self.assertEqual(state.nodeState["no"].status, NodeStatus.SKIPPED)
        state = WorkflowManager(wf).run({"n": 1})
        self.assertEqual(state.nodeState["yes"].status, NodeStatus.SKIPPED)
        self.assertEqual(state.nodeState["no"].status, NodeStatus.DONE)

    def test_type_casting(self):
        wf = make_workflow(
            [
                make_node("s", "start", params=["a", "b"]),
                make_node("c", "concat", separator="-"),
            ],
            [("s", "a", "c", "a"), ("s", "b", "c", "b")],
        )
        state = WorkflowManager(wf).run({"a": 1, "b": 2})
        self.assertEqual(out(state, "c", "result"), "1-2")

    def test_default_values_not_shared_between_nodes(self):
        a = make_node("a", "http_request")
        b = make_node("b", "http_request")
        a.config["headers"]["X"] = "1"
        self.assertEqual(b.config["headers"], {})


class ValidationTests(unittest.TestCase):
    def test_no_start_node(self):
        with self.assertRaises(ValueError):
            WorkflowManager(make_workflow([make_node("m", "math")], [])).run({})

    def test_unknown_node_in_edge(self):
        wf = make_workflow([make_node("s", "start")], [("s", "data", "ghost", "a")])
        with self.assertRaisesRegex(ValueError, "unknown node"):
            WorkflowManager(wf).run({})

    def test_unknown_port(self):
        wf = make_workflow(
            [make_node("s", "start"), make_node("m", "math")], [("s", "data", "m", "zzz")]
        )
        with self.assertRaisesRegex(ValueError, "no input port"):
            WorkflowManager(wf).run({})

    def test_cycle(self):
        wf = make_workflow(
            [make_node("s", "start"), make_node("a", "log"), make_node("b", "log")],
            [("a", "value", "b", "value"), ("b", "value", "a", "value")],
        )
        with self.assertRaisesRegex(ValueError, "cycle"):
            WorkflowManager(wf).run({})


class NodeFunctionTests(unittest.TestCase):
    def test_template_blocks_attribute_access(self):
        self.assertEqual(
            _template({"template": "hi {n}", "variables": {"n": "bob"}})["result"], "hi bob"
        )
        with self.assertRaises(ValueError):
            _template({"template": "{n.__class__}", "variables": {"n": 1}})

    def test_http_rejects_non_http_schemes(self):
        with self.assertRaises(ValueError):
            _http_request({"url": "file:///etc/passwd"})

    def test_get_value_out_of_range_uses_fallback(self):
        from relay.nodes import _get_value

        self.assertEqual(
            _get_value({"data": {"a": [1]}, "path": "a.5", "fallback": "d"})["value"], "d"
        )


if __name__ == "__main__":
    unittest.main()
