#!/usr/bin/env python3
"""Print the Second Look pilot numbers, the same figures the manager's pilot panel shows
(GET /second-look/pilot-report).

    python flask-server/scripts/second_look_report.py            # readable summary
    python flask-server/scripts/second_look_report.py --json     # the exact report the API returns

The numbers score the regular checks against the mistakes we planted ourselves. That is only possible because we
planted them, so say so wherever they are quoted. Talks to the same DATABASE_URL the server uses (a .env next to
app.py is loaded).
"""

import argparse
import json
import os
import sys

SERVER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(SERVER)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(dotenv_path=os.path.join(SERVER, ".env"))

from services.second_look_review import pilot_report  # noqa: E402
from services.second_look_scoring import MIN_VOTES, THRESHOLD  # noqa: E402


def _pct(v) -> str:
    return "n/a" if v is None else f"{round(v * 100)}%"


def _or_na(v) -> str:
    return "n/a" if v is None else str(v)


def summary(report: dict) -> str:
    lines = [
        "Second Look pilot (scored against the mistakes we planted)",
        f"  flag rule: at least {MIN_VOTES} votes and crowd concern of {THRESHOLD} or more",
        f"  checks with enough votes: {report['items_evaluated']}",
        f"  planted mistakes caught: {report['caught']} of {report['broken_items']} ({_pct(report['catch_rate'])}), "
        f"missed {report['missed']}",
        f"  correct outlines wrongly flagged: {report['false_flags']} ({_pct(report['false_flag_rate'])})",
        f"  median seconds per check: {_or_na(report['median_seconds_per_check'])}",
        f"  an expert would open {report['cases_flagged']} of {report['cases_total']} cases "
        f"({_pct(report['expert_open_share'])})",
        "  volunteers (every check scored against the planted answers):",
    ]
    for v in report["per_volunteer"]:
        lines.append(f"    {v['nickname']:<20} {v['correct']:>4} of {v['checks']:>4} checks right "
                     f"({_pct(v['accuracy'])})")
    if not report["per_volunteer"]:
        lines.append("    nobody yet")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", action="store_true", help="print the report as JSON, exactly as the API returns it")
    args = parser.parse_args()
    report = pilot_report()
    print(json.dumps(report, indent=2) if args.json else summary(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
