"""Command line: diagnose / demo / --help / --version.

Exit codes: diagnose 0 = a cause was identified · 1 = no cause found, or
the pasted text is not an Unknown-skill error · 2 = usage error. demo
0 = the demo returned the expected cause (all of them, for --all) ·
1 = it returned a different cause, or no cause · 2 = usage error.
Exit code 2 is never used for a diagnosis result.
"""

import argparse
import json
import sys

from . import __version__
from .causes import CAUSES, CAUSE_TABLE_HELP
from .demo import ALL_DEMO_IDS, CONTROL_ID, FIXTURE_IDS, list_demos, run_demo
from .diagnose import UsageError, diagnose

USAGE = """\
claude-unknown-skill diagnose <skill-name> ["<error text>"] [--project PATH] [--cloud] [--home PATH] [--json]
claude-unknown-skill demo <cause-id> [--json]
claude-unknown-skill demo --list
claude-unknown-skill demo --all [--json]
claude-unknown-skill --help
claude-unknown-skill --version"""


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="claude-unknown-skill",
        description="Why Claude Code says \"Unknown skill\" — paste the "
                    "skill name, get the one cause and the exact fix.",
        epilog=CAUSE_TABLE_HELP + "\n\n--home is a test override for the "
                "config root (default: your real home). It exists so the "
                "demo library can ship a fake home with a fake "
                "~/.claude.json; it is not a normal user flag.",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version",
                        version="claude-unknown-skill %s" % __version__)
    sub = parser.add_subparsers(dest="command")

    diag = sub.add_parser(
        "diagnose",
        help="check the skill layer by layer, return one named cause + "
             "the exact fix",
        description="Check the skill layer by layer and return the one "
                    "cause and the exact fix.",
        epilog=CAUSE_TABLE_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    diag.add_argument("skill", nargs="?",
                      help="skill name, exactly as typed or pasted")
    diag.add_argument("error_text", nargs="?", default=None,
                      help="exact error text pasted from the screen "
                           "(optional)")
    diag.add_argument("--project", default=None, metavar="PATH",
                      help="project root to search (default: current "
                           "directory)")
    diag.add_argument("--cloud", action="store_true",
                      help="the session is a cloud/Cowork session — "
                           "enables the scope check (cause 6a)")
    diag.add_argument("--home", default=None, metavar="PATH",
                      help="test override for the config root (default: "
                           "your real home); used by the demo library")
    diag.add_argument("--json", action="store_true",
                      help="machine-readable JSON on stdout")

    demo = sub.add_parser(
        "demo",
        help="run a deliberately broken demo skill and check the verdict",
        description="Run a demo fixture — a deliberately broken skill — "
                    "and check the verdict against the expected cause.",
        epilog="Demo fixtures: %s (plus %s, the negative control).\n%s"
               % (", ".join(FIXTURE_IDS), CONTROL_ID, CAUSE_TABLE_HELP),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    demo.add_argument("cause_id", nargs="?",
                      help="demo fixture to run, e.g. vscode-trust")
    demo.add_argument("--list", action="store_true",
                      help="list the demo fixtures")
    demo.add_argument("--all", action="store_true",
                      help="run all 7 cause fixtures")
    demo.add_argument("--json", action="store_true",
                      help="machine-readable JSON on stdout")
    return parser


def _print_diagnosis(diagnosis, as_json):
    if as_json:
        print(json.dumps(diagnosis.to_json()))
        return
    if diagnosis.cause is not None:
        cause = CAUSES[diagnosis.cause]
        print("Cause: %s — %s" % (diagnosis.cause, cause["name"]))
        print("Problem: %s" % diagnosis.detail)
        print("Fix: %s" % diagnosis.fix)
        if diagnosis.trust_note:
            print("%s" % diagnosis.trust_note)
        if diagnosis.checked:
            print("Checked: %s" % ", ".join(diagnosis.checked))
    elif diagnosis.detail.startswith("Not an Unknown-skill error"):
        print("Not an Unknown-skill error")
        print("Hint: %s" % diagnosis.fix)
    else:
        print(diagnosis.detail)
        if diagnosis.checked:
            print("Checked: %s" % ", ".join(diagnosis.checked))
        print("Hint: %s" % diagnosis.fix)


def _cmd_diagnose(args):
    if not args.skill:
        print("error: diagnose needs a skill name",
              file=sys.stderr)
        return 2
    try:
        diagnosis, exit_code = diagnose(
            args.skill, error_text=args.error_text,
            project=args.project, cloud=args.cloud, home=args.home)
    except UsageError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    _print_diagnosis(diagnosis, args.json)
    return exit_code


def _demo_human(result):
    diagnosis = result["diagnosis"]
    cause = diagnosis["cause"]
    if cause is not None:
        print("Cause: %s — %s" % (cause, CAUSES[cause]["name"]))
        print("Problem: %s" % diagnosis["detail"])
        print("Fix: %s" % diagnosis["fix"])
        if result.get("trust_note"):
            print("%s" % result["trust_note"])
    else:
        print(diagnosis["detail"])
    if diagnosis["checked"]:
        print("Checked: %s" % ", ".join(diagnosis["checked"]))
    expected = result["expected"] or "no cause"
    print("%s — demo %s: expected %s, got %s"
          % ("PASS" if result["pass"] else "FAIL", result["demo"],
             expected, cause or "no cause"))


def _cmd_demo(args):
    if args.list and (args.cause_id or args.all):
        print("error: --list takes no cause id and cannot combine with "
              "--all", file=sys.stderr)
        return 2
    if args.all and args.cause_id:
        print("error: --all takes no cause id", file=sys.stderr)
        return 2
    if args.list:
        for fixture_id, line in list_demos():
            tag = " (negative control)" if fixture_id == CONTROL_ID else ""
            print("%s%s — %s" % (fixture_id, tag, line))
        return 0
    if args.all:
        results = []
        all_pass = True
        for fixture_id in FIXTURE_IDS:
            result = run_demo(fixture_id)
            results.append(result)
            all_pass = all_pass and result["pass"]
        if args.json:
            print(json.dumps({"results": [
                {"demo": r["demo"], "expected": r["expected"],
                 "actual": r["actual"], "pass": r["pass"],
                 "diagnosis": r["diagnosis"]} for r in results],
                "pass": all_pass}))
        else:
            for result in results:
                print("%s %s — cause: %s"
                      % ("PASS" if result["pass"] else "FAIL",
                         result["demo"],
                         result["actual"] or "no cause"))
            passed = sum(1 for r in results if r["pass"])
            print("%d/%d demos passed" % (passed, len(results)))
        return 0 if all_pass else 1
    if not args.cause_id:
        print("error: demo needs a cause id, --list, or --all",
              file=sys.stderr)
        return 2
    if args.cause_id not in ALL_DEMO_IDS:
        print("error: unknown demo %r — run `demo --list` to see the "
              "fixtures" % args.cause_id, file=sys.stderr)
        return 2
    result = run_demo(args.cause_id)
    if args.json:
        print(json.dumps({
            "demo": result["demo"],
            "expected": result["expected"],
            "actual": result["actual"],
            "pass": result["pass"],
            "diagnosis": result["diagnosis"],
        }))
    else:
        _demo_human(result)
    return 0 if result["pass"] else 1


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "diagnose":
        return _cmd_diagnose(args)
    if args.command == "demo":
        return _cmd_demo(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
