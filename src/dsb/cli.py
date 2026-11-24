"""`dsb`: one entry point for the benchmark's tools.

  dsb data ...          pull, check and publish the data segments (docs/DATA.md)
  dsb validate ...      check case files, or card files, against the format (spec/SCHEMA.md)
  dsb expand CASE       show the conversations a runner would execute for a (fan-out) case
  dsb stats [--cases]   distribution report for cards or cases
  dsb trial ...         play cases against stand-in assistants and measure judge agreement
  dsb workbench ...     the evaluation workbench: harness, runs, UI (needs `--extra workbench`)
  dsb author STAGE ...  the authoring pipeline (docs/RUNBOOK.md)
  dsb check-plan DIR    check an area plan
  dsb quotas            recompute spec/quotas.yaml from spec/areas.yaml
  dsb dedupe ...        find near-duplicate cards or cases (needs the `dedupe` extra)

Run `dsb COMMAND --help` for each command's options.
"""
import importlib
import sys

COMMANDS = {
    "data": "dsb.data",
    "validate": "dsb.validate",
    "expand": "dsb.expand",
    "stats": "dsb.authoring.stats",
    "trial": "dsb.evaluation.trial_run",
    "workbench": "dsb.workbench.server",
    "author": "dsb.authoring.pipeline",
    "check-plan": "dsb.authoring.check_plan",
    "quotas": "dsb.authoring.quotas",
    "dedupe": "dsb.authoring.dedupe",
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd = sys.argv[1]
    if cmd not in COMMANDS:
        print(f"unknown command {cmd!r}\n{__doc__}", file=sys.stderr)
        return 2
    sys.argv = [f"dsb {cmd}"] + sys.argv[2:]
    return importlib.import_module(COMMANDS[cmd]).main()


if __name__ == "__main__":
    sys.exit(main())
