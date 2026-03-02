import argparse
import time
from datetime import datetime

import requests


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8000/pulses")
    p.add_argument("--node-id", default="node-01")
    p.add_argument("--person-id", default=None)
    p.add_argument("--station-id", default=None)
    p.add_argument("--reference", default=None)
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--interval", type=float, default=1.0)
    p.add_argument("--api-key", default=None)
    args = p.parse_args()

    headers = {}
    if args.api_key:
        headers["X-API-Key"] = args.api_key

    for i in range(args.count):
        reference = args.reference or f"ref-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{i}"
        payload = {"pulse_index": i, "simulated": True}
        r = requests.post(
            args.url,
            json={
                "node_id": args.node_id,
                "reference": reference,
                "person_id": args.person_id,
                "station_id": args.station_id,
                "payload": payload,
            },
            headers=headers,
            timeout=10,
        )
        print(r.status_code, r.text)
        time.sleep(args.interval)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
