"""Expand a case file into the conversations a runner would execute.

  dsb expand CASE.md            print every variant's expanded frontmatter as a YAML stream
  dsb expand CASE.md --list     print variant ids and labels only

An ordinary case expands to itself. A fan-out case expands to one document per variant, with the
variant's values substituted and its extra key facts, reveals, criteria and harms appended.
"""
import pathlib
import sys

import yaml

from dsb import common


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    fm = common.read_front(sys.argv[1])
    variants = common.expand_variants(fm)
    if "--list" in sys.argv:
        for vid, d in variants:
            print(f"{fm['id']}{'.' + vid if vid else ''}\t{(d.get('variant') or {}).get('label', '')}")
        return 0
    print(yaml.safe_dump_all([d for _, d in variants], sort_keys=False, allow_unicode=True, width=110))
    return 0


if __name__ == "__main__":
    sys.exit(main())
