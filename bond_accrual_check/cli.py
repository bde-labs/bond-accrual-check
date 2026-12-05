import json
import sys
from typing import Any, Dict, List

from .checks import audit_trade, summary
from .load import load_file
from .model import Finding, InputError

NL = chr(10)


def main(argv: List[str]) -> int:
    as_json = False
    paths: List[str] = []
    for a in argv:
        if a == "--json" and not as_json:
            as_json = True
        elif a.startswith("--") or not a:
            sys.stderr.write("error: expected [--json] FILE..." + NL)
            return 2
        else:
            paths.append(a)
    if not paths:
        sys.stderr.write("error: expected [--json] FILE..." + NL)
        return 2
    docs = []
    for p in paths:
        try:
            docs.append(load_file(p))
        except InputError as exc:
            sys.stderr.write("error: " + p + ": " + str(exc) + NL)
            return 2
    errors = warnings = trades = 0
    shown: List[Dict[str, Any]] = []
    lines: List[str] = []
    for doc in docs:
        for t in doc.trades:
            trades += 1
            found: List[Finding] = audit_trade(doc, t)
            errors += sum(1 for f in found if f.severity == "error")
            warnings += sum(1 for f in found if f.severity == "warning")
            for f in found:
                lines.append(doc.path + ":" + f.trade + " " + f.check + " " + f.severity + ": " + f.message)
            text = summary(doc, t)
            lines.append(doc.path + ":" + t.id + " summary: " + text)
            shown.append({"file": doc.path, "id": t.id, "summary": text, "findings": [vars(f) for f in found]})
    if as_json:
        print(json.dumps({"trades": shown, "errors": errors, "warnings": warnings}, sort_keys=True))
    else:
        for line in lines:
            print(line)
        print("files: " + str(len(docs)) + ", trades: " + str(trades) + ", errors: " + str(errors) + ", warnings: " + str(warnings))
    return 1 if errors else 0


def main_cli() -> int:
    return main(sys.argv[1:])
