#!/usr/bin/env python3
from __future__ import annotations

import json

from strategy_validation import build_report


def main():
    report = build_report()
    print(json.dumps({"ok": True, "ts": report["ts"], "items": len(report["items"])}, ensure_ascii=False))


if __name__ == '__main__':
    main()
