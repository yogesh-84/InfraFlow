#!/usr/bin/env python3
"""Bounded, controlled HTTP benchmark for an authorized InfraFlow lab."""
import argparse
import collections
import concurrent.futures
import json
import math
import statistics
import time
import urllib.request
from pathlib import Path


def request(url):
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            payload = response.read(128).decode().strip()
            if response.status != 200 or payload not in {'ok backend1', 'ok backend2', 'ok backend3'}:
                raise ValueError('Invalid response')
            return payload.split()[1], (time.perf_counter() - started) * 1000
    except (OSError, ValueError) as exc:
        return 'error', (time.perf_counter() - started) * 1000


def benchmark(url, requests, concurrency):
    start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(pool.map(request, [url] * requests))
    elapsed = time.perf_counter() - start
    counts = collections.Counter(name for name, _ in results)
    latencies = sorted(ms for name, ms in results if name != 'error')
    return {'url': url, 'requests': requests, 'concurrency': concurrency,
            'success': len(latencies), 'errors': counts['error'], 'backend_distribution': {name: counts[name] for name in ('backend1','backend2','backend3')},
            'elapsed_seconds': round(elapsed, 3), 'successful_requests_per_second': round(len(latencies) / elapsed, 2),
            'mean_success_latency_ms': round(statistics.mean(latencies), 2) if latencies else None,
            'p95_success_latency_ms': round(latencies[math.ceil(.95 * len(latencies)) - 1], 2) if latencies else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8080/healthz')
    parser.add_argument('-n', '--requests', type=int, default=60)
    parser.add_argument('-c', '--concurrency', type=int, default=4)
    parser.add_argument('--output', type=Path, help='Save JSON report')
    args = parser.parse_args()
    if not 1 <= args.requests <= 1000 or not 1 <= args.concurrency <= min(20, args.requests):
        parser.error('requests must be 1–1000; concurrency must be 1–20 and no greater than requests')
    report = benchmark(args.url, args.requests, args.concurrency)
    output = json.dumps(report, indent=2)
    print(output)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output + '\n')
    raise SystemExit(1 if report['errors'] else 0)


if __name__ == '__main__':
    main()
