"""Runs against a small local server that imitates the model API."""

import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from relay.documents import load_chunks
from relay.llm import run_llm
from relay.managers import WorkflowManager
from relay.rag import run_embed, run_retrieve
from tests.helpers import make

SCHEMA = {"type": "object", "required": ["n"], "properties": {"n": {"type": "integer"}}}


class Fake(BaseHTTPRequestHandler):
    replies: list = []  # (status, content) for chat calls, used in order
    seen: list = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.seen.append(body)
        if self.path.endswith("/embeddings"):
            status = 200
            out = {
                "data": [
                    {"index": i, "embedding": [t.count("cat"), t.count("dog"), 0.1]}
                    for i, t in enumerate(body["input"])
                ]
            }
        else:
            status, content = self.replies.pop(0)
            out = {
                "choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            }
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(out).encode())

    def log_message(self, *args):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        url = f"http://127.0.0.1:{server.server_port}/v1"
        for p in (
            patch.dict(os.environ, {"RELAY_API_BASE": url}),
            patch("relay.db._data_path", Path(folder.name)),
            patch("relay.api.BACKOFF_SECONDS", 0),
        ):
            p.start()
            self.addCleanup(p.stop)
        Fake.replies, Fake.seen = [], []


class LLMTests(Base):
    ask = {"prompt": "hi", "model": "m", "schema": SCHEMA}

    def test_retries_bad_output_and_adds_up_tokens(self):
        Fake.replies = [(200, "nope"), (200, '{"n": "x"}'), (200, '{"n": 3}')]
        out = run_llm(self.ask)
        self.assertEqual(out["data"], {"n": 3})
        self.assertEqual((out["attempts"], out["prompt_tokens"]), (3, 30))
        self.assertIn("invalid", Fake.seen[1]["messages"][-1]["content"])

    def test_retries_server_error(self):
        Fake.replies = [(503, ""), (200, "hello")]
        out = run_llm({"prompt": "hi", "model": "m"})
        self.assertEqual((out["text"], out["attempts"]), ("hello", 2))

    def test_gives_up(self):
        Fake.replies = [(200, "no")] * 2
        with self.assertRaisesRegex(RuntimeError, "after 2 attempts"):
            run_llm({**self.ask, "max_retries": 1})

    def test_client_error_is_not_retried(self):
        Fake.replies = [(401, "")]
        with self.assertRaisesRegex(RuntimeError, "401"):
            run_llm(self.ask)
        self.assertEqual(len(Fake.seen), 1)


class RagTests(Base):
    def test_chunks_keep_headings_and_respect_limit(self):
        text = "# Pets\n\n## Cats\n\n" + "Cats purr at night. " * 40
        pieces = load_chunks(text=text, max_tokens=40)
        self.assertGreater(len(pieces), 1)
        self.assertTrue(all("Cats" in p.splitlines()[1] for p in pieces))

    def test_embeds_files(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, body in (
                ("a.txt", "cat notes"),
                ("b.html", "<h1>Pets</h1><p>dog notes</p>"),
            ):
                file = Path(folder, name)
                file.write_text(body)
                run_embed({"path": str(file), "model": "m"})
        found = run_retrieve({"query": "dog", "model": "m", "top_k": 1})
        self.assertIn("dog notes", found["context"])
        self.assertTrue(found["matches"][0]["source"].endswith("b.html"))

    def test_text_and_path_together_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "exactly one"):
            run_embed({"text": "a", "path": "b", "model": "m"})

    def test_models_come_from_environment_unless_node_sets_one(self):
        env = {"RELAY_MODEL": "chat-env", "RELAY_EMBEDDING_MODEL": "embed-env"}
        with patch.dict(os.environ, env):
            run_embed({"text": "cat"})
            run_retrieve({"query": "cat"})
            Fake.replies = [(200, "a"), (200, "b")]
            run_llm({"prompt": "hi"})
            run_llm({"prompt": "hi", "model": "mine"})
        self.assertEqual(
            [body["model"] for body in Fake.seen],
            ["embed-env", "embed-env", "chat-env", "mine"],
        )

    def test_no_model_is_an_error(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "RELAY_MODEL"):
                run_llm({"prompt": "hi"})

    def test_retrieves_closest_and_replaces_source(self):
        run_embed({"text": ["cat cat", "dog dog"], "model": "m", "source": "s"})
        found = run_retrieve({"query": "dog", "model": "m", "top_k": 1})
        self.assertEqual(found["context"], "dog dog")
        run_embed({"text": "cat", "model": "m", "source": "s"})
        found = run_retrieve({"query": "dog", "model": "m"})
        self.assertEqual([m["text"] for m in found["matches"]], ["cat"])

    def test_wrong_model_is_an_error(self):
        run_embed({"text": "cat", "model": "m"})
        with self.assertRaisesRegex(ValueError, "nothing embedded"):
            run_retrieve({"query": "cat", "model": "other"})

    def test_rag_workflow(self):
        Fake.replies = [(200, "answer")]
        workflow = make(
            {
                "docs": ("embed", {"text": "cat facts", "model": "m"}),
                "find": ("retrieve", {"query": "cat", "model": "m"}),
                "answer": ("llm", {"model": "m"}),
            },
            ["docs.collection find.collection", "find.context answer.prompt"],
        )
        state = WorkflowManager(workflow).run().nodeState
        self.assertEqual(state["answer"].outputPortState["text"].value, "answer")
