"""Workflow persistence. A connection is opened per operation, so the database
is never locked while the build loop is waiting for input."""

from contextlib import closing
from uuid import uuid4

from relay.builder import Builder
from relay.db import db_init, get_conn
from relay.models.workflow import Workflow


class WorkflowStore:
    def __init__(self):
        ok, error = db_init()
        if not ok:
            raise RuntimeError(f"Could not initialise the database: {error}")

    def _execute(self, query: str, params: list | None = None):
        with closing(get_conn()) as conn:
            return conn.execute(query, params or []).fetchall()

    def create(self, name: str, description: str = "") -> bool:
        """Create a workflow holding just a start node. False if the name is taken."""
        if self.get(name) is not None:
            return False
        workflow = Workflow(id=uuid4().hex, name=name, description=description)
        Builder(workflow).add_node("start", "start")
        self._execute(
            "INSERT INTO workflows (workflow_name, definition) VALUES (?, ?)",
            [name, workflow.model_dump_json()],
        )
        return True

    def get(self, name: str) -> Workflow | None:
        rows = self._execute(
            "SELECT definition FROM workflows WHERE workflow_name = ?", [name]
        )
        return Workflow.model_validate_json(rows[0][0]) if rows else None

    def save(self, workflow: Workflow):
        rows = self._execute(
            "UPDATE workflows SET definition = ? WHERE workflow_name = ? "
            "RETURNING workflow_id",
            [workflow.model_dump_json(), workflow.name],
        )
        if not rows:
            raise RuntimeError(f"Workflow {workflow.name!r} no longer exists")

    def delete(self, name: str) -> bool:
        return bool(
            self._execute(
                "DELETE FROM workflows WHERE workflow_name = ? RETURNING workflow_id",
                [name],
            )
        )

    def list_names(self) -> list[str]:
        rows = self._execute(
            "SELECT workflow_name FROM workflows ORDER BY workflow_name"
        )
        return [name for (name,) in rows]
