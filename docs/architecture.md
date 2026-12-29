# Architecture and theory

## Problem and objective

A single web server concentrates capacity and failure risk. InfraFlow uses a reverse proxy and three independent Apache processes to spread requests and keep the lab reachable after a selected backend failure. This demonstrates service resilience, not end-to-end high availability: the proxy, monitor and container host are not redundant.

## Eight implementation modules

| Module | Implementation |
|---|---|
| Network configuration | Compose `frontend` and isolated `backend` bridge networks. Docker service names provide internal DNS; host ports are loopback-only. |
| Apache backend configuration | Three official HTTPD Linux containers with read-only static content and identity health endpoints. |
| Nginx reverse proxy | A common port 80 listener, named upstream pool, HTTP/1.1, forwarding headers, timeouts and request logs. |
| Load-balancing policy | Validated startup script chooses round-robin, weighted round-robin or least-connections. |
| Backend health monitoring | Parallel Python HTTP probes validate status and response identity. Nginx uses independent passive failure handling. |
| System monitoring | `/proc/stat`, `/proc/meminfo`, `/proc/net/dev` and root filesystem usage; status rendered via JSON and dashboard. |
| Automation and administration | Compose service control, Bash helper, benchmark and failover demo. |
| Testing and reporting | Unit tests, Compose smoke scenarios and benchmark JSON reports. |

## Request and failure behavior

1. Client connects to the Nginx host port, then Nginx chooses an upstream from the configured pool.
2. Nginx forwards the request, preserving client-related headers for the backend and logs which upstream was used.
3. Apache serves the demo page or returns `ok backendN` for `/healthz`; Nginx returns the response to the client.
4. If an eligible request fails due to a connection error, timeout or selected 5xx, Nginx can try the next upstream, up to three attempts within the configured retry window. `max_fails=1` and `fail_timeout=10s` enable passive failure accounting per peer. Not all errors and non-idempotent requests are retried. Failover is therefore conditional, not instantaneous or guaranteed.
5. Nginx resolves backend service names through Docker's local resolver. The shared upstream zone and `resolve` parameters are supported by open-source Nginx starting in 1.27.3; this project uses the 1.28 image line. DNS changes may take several seconds to propagate.
6. Python independently probes each backend and the full path via Nginx. It records initial and changed statuses and labels the overall state as operational, degraded, or unavailable. It detects stale monitoring samples, but never changes Nginx configuration.

## Policies

- Round robin: simple distribution when server capacity is similar. Exact order is not guaranteed because health probes and concurrent clients also use the pool.
- Weighted round robin: give more traffic to larger servers. Default proportions 3:2:1 correspond to approximately 50%, 33%, 17% in the steady state.
- Least connections: choose the upstream with fewer active connections. Short sequential requests may look similar to round robin; concurrent workloads with differing request durations reveal the distinction.

## Monitoring interpretation

HTTP latency is the monitor's round-trip probe time, not every user request's latency. CPU is estimated from deltas between procfs CPU samples, memory from total minus available memory, disk from root filesystem usage, and network rates from non-loopback interface counters. CPU and memory can be host-wide in a containerized environment; root disk may be an overlay; network rates reflect the monitor namespace. No metrics are claimed for individual Apache hosts. First CPU/network sample has no prior baseline and may display as unavailable.

Data is polled every 5 seconds by default. History retains 60 samples and events retain 30 entries. These are in memory and reset on monitor restart. API: `GET /api/status`. Dashboard traffic is separate from the load-balanced demo site.

## References

- [Nginx upstream module](https://nginx.org/en/docs/http/ngx_http_upstream_module.html)
- [Nginx proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)
- [Docker Compose networking](https://docs.docker.com/compose/how-tos/networking/)
- [Apache HTTP Server documentation](https://httpd.apache.org/docs/2.4/)
