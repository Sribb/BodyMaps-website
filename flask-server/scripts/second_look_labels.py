#!/usr/bin/env python3
"""Export the Second Look crowd answers as training labels, one JSON line per outline the crowd has settled.

    python flask-server/scripts/second_look_labels.py                     # a short summary
    python flask-server/scripts/second_look_labels.py --out labels.jsonl  # the labels, plus the summary

Each line is one AI outline (case, structure, the three slices and pictures shown) with the crowd's label (right,
too_much or too_little), the weighted concern, the answer counts and the tapped spots. That is the training data for a
future outline checker, a model that learns which outlines are wrong so people only see the ones it is unsure about.
In this pilot every outline is a public PanTS expert outline, some broken on purpose, so each line also carries the
planted answer; labels on real model output will not have one. Talks to the same DATABASE_URL the server uses (a .env
next to app.py is loaded). Read only: it changes nothing.
"""

import argparse
import json
import os
import sys

SERVER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(SERVER)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(dotenv_path=os.path.join(SERVER, ".env"))

from services.second_look_review import labels_summary, training_labels  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", help="write the labels here as JSON lines")
    args = parser.parse_args()
    labels = training_labels()
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(rec) + "\n" for rec in labels)
        print(f"wrote {len(labels)} lines to {args.out}")
    print(labels_summary(labels))
    return 0


if __name__ == "__main__":
    sys.exit(main())
