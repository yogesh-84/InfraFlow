# Test plan and evaluation

The following is a reproducible plan. Expected outcomes are not actual measured results. Record your own run output, timestamp, CPU/RAM allocation, versions, request count, concurrency and policy in the project report.

| ID | Test | Procedure | Expected |
|---|---|---|---|
| T1 | Configuration | `docker compose config --quiet`, `docker compose exec nginx nginx -t` | Configurations valid. |
| T2 | Connectivity | `curl -fsS http://127.0.0.1:8080/healthz` | HTTP 200 and backend identity. |
| T3 | Round robin | `python3 scripts/smoke_test.py` | Three reachable identities; roughly balanced counts. |
| T4 | Failure | `docker compose stop backend2`, smoke test `--scenario outage` | Backend2 down; others serve requests; monitor degraded. |
| T5 | Recovery | `docker compose start backend2`, smoke test `--scenario recovery` | All three available and monitor operational after convergence. |
| T6 | Weighted | `bash scripts/lab.sh policy weighted`; benchmark 120 sequential requests | Backend1 > backend2 > backend3 with default weights. |
| T7 | Least connections | Set least-connections; run controlled concurrent benchmark | All healthy peers eligible; distribution depends on active workload. |
| T8 | Resource monitoring | Inspect dashboard and API; compare with monitor container procfs | Values reported with monitoring-scope caveat. |
| T9 | No healthy backend | Stop all Apache services temporarily; request site, inspect dashboard | Proxy fails and monitor unavailable; restart all three afterward. |
| T10 | Invalid policy | Run lab in a separate test environment with unsupported policy | Startup validation rejects invalid values. |

T4/T5 are automated together by `bash scripts/failover-demo.sh`; run with default ports and round robin. The script waits for health convergence rather than assuming an instantaneous transition. Change the smoke-test URL flags if you modify ports. `python3 -m unittest discover -s tests -v` exercises the Python HTTP monitor, API, transitions, metrics schema, benchmark and static configuration invariants without Docker.

## Performance comparison

Keep request count, concurrency, host and backend workload unchanged between policy tests. Run a warm-up and at least three repeated measurements per policy, reporting the median and spread. Example:

```bash
bash scripts/lab.sh policy round-robin
python3 scripts/benchmark.py -n 60 -c 4
for run in 1 2 3; do
  python3 scripts/benchmark.py -n 120 -c 6 --output "reports/rr-${run}.json"
done
```

Repeat for weighted and least-connections with distinct filenames. Save JSON reports and screenshots from your live lab to support the written project evaluation. Do not compare sample numbers from unrelated hardware or claim production capacity from this lab.

### Results sheet (fill after deployment)

| Policy/scenario | Requests | Success | Errors | Req/s | Mean ms | p95 ms | Backend 1/2/3 counts |
|---|---:|---:|---:|---:|---:|---:|---|
| Round robin | | | | | | | |
| Weighted | | | | | | | |
| Least connections | | | | | | | |
| Degraded (backend2 down) | | | | | | | |

### Suggested viva topics

- Reverse proxy vs forward proxy; network-layer vs application-layer balancing.
- Round robin, weighted round robin, least connections and when to choose each.
- Container network addressing, internal DNS, private networks and host port mapping.
- Active observability vs passive Nginx health detection; retry boundaries and recovery.
- CPU, memory, disk and network metrics, sampling limitations, and latency percentiles.
- Why a single load balancer is a single point of failure and what production redundancy requires.
