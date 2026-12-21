import sys
from argparse import ArgumentParser

from relay.repl import BuildShell
from relay.runner import parse_inputs, run_workflow
from relay.store import WorkflowStore


class CLI:
    def __init__(self, argv: list[str] | None = None):
        parser = ArgumentParser(prog="relay")
        commands = parser.add_subparsers(dest="commands", required=True)

        workflow_parser = commands.add_parser("workflow")
        workflow_cmds = workflow_parser.add_subparsers(dest="actions", required=True)

        create_command = workflow_cmds.add_parser("create")
        create_command.add_argument("name")
        create_command.add_argument("--description", default="")
        create_command.set_defaults(func=self.create_workflow)

        build_command = workflow_cmds.add_parser("build")
        build_command.add_argument("name")
        build_command.set_defaults(func=self.build_workflow)

        run_command = workflow_cmds.add_parser("run")
        run_command.add_argument("name")
        run_command.add_argument("--input", help="start data as a JSON object")
        run_command.add_argument(
            "-p", "--param", action="append", help="key=value, may be repeated"
        )
        run_command.set_defaults(func=self.run_workflow)

        delete_command = workflow_cmds.add_parser("delete")
        delete_command.add_argument("name")
        delete_command.set_defaults(func=self.delete_workflow)

        list_command = workflow_cmds.add_parser("list")
        list_command.set_defaults(func=self.list_workflows)

        args = parser.parse_args(argv)
        try:
            self.store = WorkflowStore()
            args.func(args)
        except (ValueError, RuntimeError) as exc:
            sys.exit(f"Error: {exc}")

    def create_workflow(self, args):
        if not self.store.create(args.name, args.description):
            sys.exit(f"Workflow {args.name!r} already exists")
        print(f"Created {args.name!r}. Next: relay workflow build {args.name}")

    def build_workflow(self, args):
        BuildShell(self.store, args.name).run()

    def run_workflow(self, args):
        workflow = self.store.get(args.name)
        if workflow is None:
            sys.exit(f"Workflow {args.name!r} does not exist")
        if not run_workflow(workflow, parse_inputs(args.input, args.param)):
            sys.exit(1)

    def delete_workflow(self, args):
        if not self.store.delete(args.name):
            sys.exit(f"Workflow {args.name!r} does not exist")
        print(f"Deleted {args.name!r}")

    def list_workflows(self, args):
        names = self.store.list_names()
        if not names:
            print("No workflows found")
        for name in names:
            print(name)
