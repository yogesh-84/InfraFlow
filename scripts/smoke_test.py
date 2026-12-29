#!/usr/bin/env python3
"""Verify actual HTTP distribution, monitor state, backend outage and recovery."""
import argparse
import json
import time
import urllib.request
from collections import Counter


def get(url):
    with urllib.request.urlopen(url, timeout=6) as response:
        assert response.status == 200
        return response.read().decode().strip()


def wait_for(predicate, seconds=75):
    deadline = time.monotonic() + seconds
    last = None
    while time.monotonic() < deadline:
        try:
            last = predicate()
            if last:
                return last
        except (OSError, ValueError, AssertionError) as exc:
            last = str(exc)
        time.sleep(2)
    raise AssertionError(f'Timed out waiting for condition (last result: {last})')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scenario', choices=['baseline','outage','recovery'], default='baseline')
    parser.add_argument('--web', default='http://127.0.0.1:8080')
    parser.add_argument('--dashboard', default='http://127.0.0.1:9090')
    parser.add_argument('--algorithm', choices=['round-robin','weighted','least-connections'], default='round-robin')
    args = parser.parse_args()
    expected = {'backend1','backend2','backend3'}
    wanted = expected - {'backend2'} if args.scenario == 'outage' else expected
    desired_state = 'degraded' if args.scenario == 'outage' else 'operational'
    def status_ok():
        data = json.loads(get(args.dashboard + '/api/status'))
        actual = {b['name'] for b in data.get('backends', []) if b['healthy']}
        return data if (data.get('state') == desired_state and actual == wanted and data.get('algorithm') == args.algorithm) else None
    data = wait_for(status_ok)
    assert data['metrics']['scope'], 'Missing resource scope'
    assert 'InfraFlow' in get(args.dashboard), 'Dashboard missing'
    def route_test():
        counts = Counter(get(args.web + '/healthz').removeprefix('ok ') for _ in range(60))
        if set(counts) != wanted:
            return None
        return counts
    counts = wait_for(route_test)
    if args.scenario == 'baseline' and args.algorithm == 'round-robin':
        # Background monitor also sends requests, so use tolerance rather than exact counts.
        assert max(counts.values()) - min(counts.values()) <= 8, counts
    print(f'PASS {args.scenario}: state={data["state"]}, distribution={dict(counts)}')


if __name__ == '__main__':
    main()
