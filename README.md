# InfraFlow

**Automated High-Availability Web Infrastructure and Network Load Balancing System**

A Linux networking and DevOps lab that distributes HTTP requests across three Apache backend servers with Nginx, observes service availability in real time, and demonstrates backend failover and recovery. Designed around an isolated Docker Compose network, it can run on a single Linux machine or VM without installing each service directly on the host.

## Architecture

```mermaid
flowchart LR
    Client[Client / browser] -->|HTTP :8080| LB[Nginx reverse proxy]
    subgraph Backend network - isolated
      LB --> B1[Apache backend1]
      LB --> B2[Apache backend2]
      LB --> B3[Apache backend3]
      M[Python monitor] -. HTTP health checks .-> B1
      M -. HTTP health checks .-> B2
      M -. HTTP health checks .-> B3
    end
    M -. End-to-end probe .-> LB
    Admin[Administrator] -->|Dashboard :9090| M
```

Only Nginx and the monitor have published loopback ports. Apache services communicate by Docker DNS on a private backend network. Each server returns an identity on `/healthz`; its home page also identifies which backend served the request.

## Features

- Nginx reverse proxy with round-robin, weighted round-robin and least-connections policies.
- Three Apache servers with independent health endpoints and demo pages.
- Passive upstream failure detection, retry of eligible HTTP requests, and dynamic DNS resolution for re-created backends.
- Python background health polling, service state transitions, latency, bounded history and a responsive web dashboard.
- Linux CPU, memory, filesystem and network rate sampling, explicitly scoped to the monitoring environment.
- Bash lab management, an automated outage/recovery demonstration, a bounded benchmarking utility with JSON reports, and unit + integration test definitions.

## Quick start

Prerequisites: Git, Docker Engine with Docker Compose v2 (`docker compose up --wait` support), and Python 3.10+ for local scripts/tests. Run in a Linux terminal (Ubuntu, Debian, Fedora, or Linux VM); Docker Desktop with Linux containers also works.

```bash
# Clone this repository and enter it
git clone https://github.com/yogesh-84/InfraFlow.git
cd InfraFlow
cp .env.example .env
docker compose config --quiet
bash scripts/lab.sh start
```

Open these addresses on the machine running the lab:

| Service | Address |
|---|---|
| Load-balanced site | http://127.0.0.1:8080 |
| Monitoring dashboard | http://127.0.0.1:9090 |
| JSON status API | http://127.0.0.1:9090/api/status |

Use a loop to observe the distribution:

```bash
for i in $(seq 1 9); do curl -fsS http://127.0.0.1:8080/healthz; done
```

Example responses (illustrative, not measured): `ok backend1`, `ok backend2`, `ok backend3`. The monitor also sends background requests, so exact sequences may vary.

## Load-balancing policies

| Policy | Intended behavior |
|---|---|
| `round-robin` | Default; roughly equal distribution between healthy nodes. |
| `weighted` | Default weights 3:2:1; higher-capacity nodes receive more requests. |
| `least-connections` | Prefer the server with the fewest active connections; ties are balanced. |

```bash
bash scripts/lab.sh policy weighted
python3 scripts/benchmark.py -n 120 -c 1 --output reports/weighted.json
bash scripts/lab.sh policy least-connections
python3 scripts/benchmark.py -n 120 -c 6 --output reports/least-connections.json
bash scripts/lab.sh policy round-robin
```

Policy updates recreate Nginx and monitor; expect a brief interruption and loss of in-memory status history. Weights, polling and host ports can be adjusted in `.env`. Shell-exported Compose environment variables override `.env` values; unset them for predictable persistent configuration.

## Demonstrate outage and recovery

With default ports and round-robin enabled:

```bash
bash scripts/failover-demo.sh
```

The script verifies all three backends, stops `backend2`, checks that Nginx remains reachable via backends 1 and 3 and the dashboard reports `degraded`, restarts backend2, and verifies that all three return. It attempts to restore the backend even on failure. Alternatively, use `docker compose stop backend2` and `docker compose start backend2` and observe the dashboard.

Nginx uses passive checks and bounded retries; Python health probes are observational, **not** a mechanism for proactively editing the upstream configuration. DNS convergence, retries, and sampling introduce a short transition period. See [architecture](docs/architecture.md) for details.

## Benchmark and report

```bash
python3 scripts/benchmark.py -n 120 -c 5 --output reports/baseline.json
```

The output contains request counts by backend, successful requests/s, mean and p95 successful-response latency, and errors. Run only against your own lab. Limits are 1–1000 requests and 1–20 concurrent workers. Customer-facing throughput and SLA cannot be inferred from this simple HTTP health-endpoint test.

## Tests

```bash
python3 -m unittest discover -s tests -v
for file in scripts/*.sh; do bash -n "$file"; done
sh -n nginx/start.sh
docker compose config --quiet
bash scripts/lab.sh start
bash scripts/failover-demo.sh
```

The Python tests use actual local HTTP test servers to verify response identity, monitoring state transitions, the status API, benchmark results and static configuration expectations. The Compose smoke checks require running containers; `.github/workflows/ci.yml` defines the full Docker-backed CI exercise. No fabricated runtime or benchmark results are included.

## Administration

```bash
bash scripts/lab.sh status
bash scripts/lab.sh logs nginx
bash scripts/lab.sh logs monitor
docker compose exec nginx nginx -t
docker compose exec nginx wget -qO- http://backend1/healthz
bash scripts/lab.sh stop
```

## Repository structure

```text
InfraFlow/
├── compose.yaml             # Services, networks, health checks
├── .env.example             # Configurable policy, weights, ports and interval
├── nginx/                   # Validated policy template and startup script
├── backends/                # Three Apache pages and health endpoints
├── monitor/                 # Python monitoring API and web dashboard
├── scripts/                 # Lab management, benchmark, failover checks
├── tests/                   # Python unit and local HTTP integration tests
├── docs/                    # Theory, implementation, test and troubleshooting guides
└── .github/workflows/       # Automated Docker-backed CI definition
```

## Documentation

- [Architecture and concepts](docs/architecture.md)
- [Deployment and troubleshooting](docs/deployment.md)
- [Testing and evaluation](docs/testing.md)

## Scope and limitations

This is an educational lab, not production-ready highly available infrastructure. One Nginx instance remains a single point of failure; monitoring is sampled and in-memory; there is no authentication or TLS. Ports bind to localhost by default. Backend pages intentionally differ for the demo; real distributed applications need consistent content and shared/session state. Image tags track their selected release lines rather than immutable digests. Deploy redundantly, secure access, add centralized monitoring/persistence and implement tested TLS and recovery before production use.

**Project maintainer:** Yogesh Kamble
