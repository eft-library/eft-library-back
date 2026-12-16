"""Summarize one window of FastAPI logs using nearest-rank p95."""

import argparse
from collections import defaultdict
from datetime import datetime
import json
from math import ceil
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from util.api_performance import route_template


ACCESS_LOG = re.compile(r'"(GET|POST) (\S+)" (\d{3}) - (\d+\.\d+)s$')
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
METRICS = ("duration_ms", "db_ms", "db_queries", "external_calls", "external_ms", "kafka_ms", "response_bytes")


def p95(rows, key):
    values = sorted(row[key] for row in rows if row.get(key) is not None)
    return round(values[ceil(len(values) * 0.95) - 1], 3) if values else None


def records(paths, legacy, prefix, start, end):
    for path in paths:
        with path.open(encoding="utf-8") as log:
            for line in log:
                if path.suffix == ".jsonl":
                    event = json.loads(line)
                    if event.get("service") != "fastapi" or not event.get("timestamp"):
                        continue
                    message = event["message"]
                    timestamp = datetime.fromisoformat(event["timestamp"])
                    if timestamp.tzinfo is not None:
                        timestamp = timestamp.astimezone(ZoneInfo("Asia/Seoul")).replace(tzinfo=None)
                else:
                    message = line.rstrip()
                    match = TIMESTAMP.match(message)
                    if match is None:
                        continue
                    timestamp = datetime.fromisoformat(match[0])
                if not start <= timestamp < end:
                    continue
                if legacy:
                    match = ACCESS_LOG.search(message)
                    if match is None:
                        continue
                    method, path_info, status, seconds = match.groups()
                    route = route_template(path_info, prefix)
                    if route is None:
                        continue
                    row = {"method": method, "route": route, "status": int(status),
                           "duration_ms": float(seconds) * 1000}
                else:
                    _, marker, payload = message.partition("api_performance {")
                    if not marker:
                        continue
                    row = json.loads("{" + payload)
                yield timestamp, row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    parser.add_argument("--start", required=True, type=datetime.fromisoformat, help="KST inclusive")
    parser.add_argument("--end", required=True, type=datetime.fromisoformat, help="KST exclusive")
    parser.add_argument("--legacy", action="store_true", help="Read old access logs with partial status coverage")
    parser.add_argument("--prefix", default="/api", help="API prefix for old access logs")
    args = parser.parse_args()
    if args.start.tzinfo or args.end.tzinfo or args.start >= args.end:
        parser.error("use increasing KST timestamps without a UTC offset")

    groups = defaultdict(list)
    timestamps = []
    for timestamp, row in records(args.logs, args.legacy, args.prefix, args.start, args.end):
        groups[(row["method"], row["route"])].append(row)
        timestamps.append(timestamp)

    print(json.dumps({
        "start_kst": args.start.isoformat(),
        "end_kst_exclusive": args.end.isoformat(),
        "first_matching_record_kst": min(timestamps).isoformat() if timestamps else None,
        "last_matching_record_kst": max(timestamps).isoformat() if timestamps else None,
        "legacy_partial_status_coverage": args.legacy,
        "routes": [
            {
                "method": method,
                "route": route,
                "observed_requests": len(rows),
                "observed_http_4xx_pct": round(100 * sum(400 <= r["status"] < 500 for r in rows) / len(rows), 3),
                "observed_http_5xx_pct": round(100 * sum(r["status"] >= 500 for r in rows) / len(rows), 3),
                "http_429_pct": None if args.legacy else
                    round(100 * sum(r["status"] == 429 for r in rows) / len(rows), 3),
                **{f"p95_{key}": p95(rows, key) for key in METRICS},
            }
            for (method, route), rows in sorted(groups.items(), key=lambda group: -len(group[1]))
        ],
    }, indent=2))


if __name__ == "__main__":
    main()
