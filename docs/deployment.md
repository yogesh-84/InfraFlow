# Deployment and troubleshooting

## Lab requirements

- Linux host or Linux VM; Docker Engine and Compose v2, Git, Python 3.10+, curl.
- Internet access to pull the official container images on the first run.
- Ports 8080 and 9090 free, or configure `WEB_PORT` and `DASHBOARD_PORT` in `.env`.

## Run

1. Clone the repository; copy `.env.example` to `.env` if customization is needed.
2. Run `docker compose config` to inspect resolved services and environment values.
3. Launch `docker compose up -d --wait`. Check `docker compose ps`.
4. Test the proxy using `curl -fsS http://127.0.0.1:8080/healthz` and open the dashboard at `http://127.0.0.1:9090`.
5. Stop just one backend for the fault demonstration; restore it with `docker compose start backend2`.
6. Remove lab containers and networks with `docker compose down`.

Host ports are intentionally bound to loopback. If running remotely over SSH, keep them private and use tunnel forwarding from your workstation:

```bash
ssh -L 8080:127.0.0.1:8080 -L 9090:127.0.0.1:9090 user@your-lab-vm
```

Do not expose the unauthenticated dashboard on the internet.

## Network administration

Docker provides IP addressing, bridge isolation, and DNS automatically. Inspect the actual subnets rather than hard-coding addresses:

```bash
docker network ls
docker network inspect infraflow_backend
docker compose exec nginx cat /etc/resolv.conf
docker compose exec nginx wget -qO- http://backend1/healthz
docker compose exec nginx wget -qO- http://backend2/healthz
docker compose exec nginx wget -qO- http://backend3/healthz
ip addr
ip route
ss -tuln
```

The isolated backend bridge has no direct host-published Apache ports. Its services are resolved by their Docker names. If a future VM-based setup uses separate addresses, set `BACKEND_1_URL`, `BACKEND_2_URL`, `BACKEND_3_URL` and `PROXY_URL` for the monitoring process, and adapt the Nginx upstream names/resolver to that VM network. The provided Compose deployment is the implementation; a multi-VM deployment is not pre-provisioned.

## Typical problems

| Symptom | Diagnosis and fix |
|---|---|
| Docker command not found | Install Docker Engine/Compose for your OS; ensure local user is authorized to use Docker. |
| Port already in use | Change the host port in `.env`, recreate the service, and update test URLs. |
| Nginx restart loop | `docker compose logs nginx`; verify valid policy and weight values (1–999). |
| Proxy 502 | Check backend state and service DNS; `docker compose exec nginx wget -qO- http://backend1/healthz`; inspect Nginx logs. |
| Dashboard starting/degraded | Wait a polling interval; inspect monitor logs and HTTP identity response. |
| Backend does not reappear immediately | Restart backend, wait for DNS refresh and the passive failure window, then repeat requests. |
| Metrics look different from host tools | Monitor procfs, filesystem, and network namespace may differ; compare the same scope. |

Useful logs: `docker compose logs --tail 100 nginx monitor backend1 backend2 backend3`. For Linux VM services installed natively, use `systemctl status nginx`, `systemctl status apache2` (or `httpd` on RHEL), and `journalctl -u nginx`. For resources use `df -h`, `free -h`, `ps aux`.
