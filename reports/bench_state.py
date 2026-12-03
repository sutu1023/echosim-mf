"""Measure one existing EchoSim run with authenticated, read-only HTTP requests."""

import argparse
import concurrent.futures
import getpass
import http.client
import http.cookies
import json
import math
import sys
import threading
import time
from collections import Counter
from urllib.parse import quote, urlsplit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--password-stdin", action="store_true")
    parser.add_argument("--clients", type=int, default=20)
    parser.add_argument(
        "--duration",
        type=int,
        default=60,
        help="Seconds with concurrent clients continuously reading status.",
    )
    args = parser.parse_args()
    url = urlsplit(args.base_url)
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
    ):
        parser.error(
            "Expected an HTTP(S) origin without credentials or query parameters."
        )
    if url.scheme == "http" and url.hostname not in ("localhost", "127.0.0.1", "::1"):
        parser.error("Use HTTPS outside loopback.")
    if args.clients < 1 or args.duration < 1:
        parser.error("Clients and duration must be positive.")

    def response_id(data):
        return data.get("run_id") or data.get("id")

    factory = (
        http.client.HTTPSConnection
        if url.scheme == "https"
        else http.client.HTTPConnection
    )

    def connect():
        return factory(url.hostname, port=url.port, timeout=10)

    prefix = url.path.rstrip("/") + "/api/v1"
    path = (
        prefix
        + "/projects/"
        + quote(args.project, safe="")
        + "/runs/"
        + quote(args.run, safe="")
    )
    password = (
        sys.stdin.readline().rstrip("\r\n")
        if args.password_stdin
        else getpass.getpass("EchoSim password: ")
    )
    warm_connection = connect()
    try:
        warm_connection.request(
            "POST",
            prefix + "/auth/login",
            body=json.dumps({"username": args.username, "password": password}).encode(),
            headers={"Content-Type": "application/json"},
        )
        auth = warm_connection.getresponse()
        auth.read()
        if auth.status != 200:
            raise SystemExit(f"Login returned HTTP {auth.status}")
        jar = http.cookies.SimpleCookie()
        for key, value in auth.getheaders():
            if key.lower() == "set-cookie":
                jar.load(value)
        cookie = "; ".join(f"{name}={item.value}" for name, item in jar.items())
        if not cookie:
            raise SystemExit("Login did not issue a session cookie.")
        headers = {"Cookie": cookie}
        warm_connection.request("GET", path, headers=headers)
        warmup = warm_connection.getresponse()
        body = warmup.read()
        warm_payload = json.loads(body) if warmup.status == 200 else {}
        if warmup.status != 200 or response_id(warm_payload) != args.run:
            raise SystemExit(f"Expected the requested run, got HTTP {warmup.status}")
    finally:
        warm_connection.close()

    gate = threading.Barrier(args.clients + 1)
    start = None

    def worker():
        connection = connect()
        timings = []
        failures = Counter()
        gate.wait()
        try:
            while time.monotonic() < start + args.duration:
                issued = time.perf_counter()
                try:
                    connection.request("GET", path, headers=headers)
                    response = connection.getresponse()
                    payload = response.read()
                    elapsed = (time.perf_counter() - issued) * 1000
                    if response.status != 200:
                        failures[f"HTTP_{response.status}"] += 1
                    elif response_id(json.loads(payload)) != args.run:
                        failures["wrong_run"] += 1
                    else:
                        timings.append(elapsed)
                except (OSError, http.client.HTTPException, ValueError) as error:
                    failures[type(error).__name__] += 1
                    connection.close()
                    connection = connect()
        finally:
            connection.close()
        return timings, failures

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.clients) as pool:
        futures = [pool.submit(worker) for _ in range(args.clients)]
        start = time.monotonic()
        gate.wait()
        results = [future.result() for future in futures]
    window = max(args.duration, time.monotonic() - start)
    timings = sorted(ms for group, _ in results for ms in group)
    failures = Counter()
    for _, errors in results:
        failures.update(errors)
    total = len(timings) + sum(failures.values())

    def percentile(value):
        return (
            round(timings[math.ceil(len(timings) * value) - 1], 2) if timings else None
        )

    print(
        json.dumps(
            {
                "clients": args.clients,
                "duration_seconds": args.duration,
                "requests": total,
                "successful": len(timings),
                "errors": dict(failures),
                "error_percent": round(100 * sum(failures.values()) / max(total, 1), 3),
                "success_per_second": round(len(timings) / window, 2),
                "p50_ms": percentile(0.5),
                "p95_ms": percentile(0.95),
            },
            indent=2,
        )
    )
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main())
