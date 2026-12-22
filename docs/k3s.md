# k3s

The same stack as `docker-compose.yml`, as Kustomize manifests for k3s (a lightweight
Kubernetes distribution). Monitoring (Prometheus,
Grafana) stays in Compose for now.

## Layout

```
infra/kustomization.yaml     ConfigMaps from infra/ files: nginx, Postgres init, RabbitMQ config and definitions
k3s/base/                    namespace famtasks, workloads, services, Ingress
  config.env                 non-secret settings (the names of .env)
  services/<name>.yaml       Deployment + Service of a Python service: image and its own env
  services/python-service.yaml   what all of them share, applied as a patch: init containers, probes, security, common env
  gateway/                   nginx Deployment and the cluster's upstreams.conf
k3s/overlays/local/          local cluster: secrets from secrets.env (gitignored), images famtasks/*:dev
```

| Compose | Kubernetes |
|---|---|
| `postgres`, `rabbitmq` with volumes | StatefulSets with a PersistentVolumeClaim each (k3s `local-path`) |
| `rabbitmq-init` (one-shot) | init container `rabbitmq-topology` in each Python service (the import is idempotent) |
| `depends_on: service_healthy` | init container `wait-for-postgres`, then probes |
| Dockerfile `HEALTHCHECK` | `startupProbe` and `livenessProbe` on `/health`, `readinessProbe` on `/ready` |
| `nginx` on port 80 | Traefik Ingress → the same nginx gateway → services |
| `.env` | ConfigMap `famtasks-config` + Secret `famtasks-secrets` |

The gateway stays behind Traefik so routing, the common error format, rate limits, security
headers and the hidden iCal token are configured once (`infra/nginx`). Only the resolver and
service addresses differ: `infra/nginx/snippets/upstreams.conf` for Compose,
`k3s/base/gateway/upstreams.conf` for the cluster.

## Run locally (k3d)

[k3d](https://k3d.io) runs k3s in Docker, so it works with Docker Desktop on Windows too.
Requirements: Docker, `kubectl`, `k3d`, `make`. Port 80 must be free (stop Compose first, or
pass `K3S_HTTP_PORT=8080`).

```bash
make k3s-cluster     # k3d cluster "famtasks", Traefik on localhost:80
make k3s-images      # build with Compose (frontend without mocks), import into the cluster
make k3s-up          # creates secrets.env from the example if missing, applies, waits
./scripts/smoke-test.sh
```

The app is on http://localhost. `make k3s-down` deletes the namespace with its volumes,
`make k3s-delete-cluster` the whole cluster. After code changes: `make k3s-images`, then
`kubectl -n famtasks rollout restart deployment/<name>` (the tag `dev` does not change, so
Kubernetes does not see a new image by itself).

On a k3s server instead of k3d, import the images with
`docker save famtasks/<name>:dev | sudo k3s ctr images import -` and run `make k3s-up`.

## Replicas

Everything runs as one replica:

- collab-service keeps WebSocket connections in the process and is replaced with `Recreate`
  (see [realtime.md](realtime.md));
- nginx counts rate limits per pod, so a second replica doubles them;
- each Python service applies migrations when it starts, so replicas would race on the first
  start. Scaling user, task, calendar or analytics service needs migrations as a separate Job.

## Notes

- Postgres creates the service roles from `secrets.env` on its first start only. After changing
  a password, delete the volume: `kubectl -n famtasks delete pvc data-postgres-0`.
- k3s puts client traffic through a load balancer that hides the client address, so nginx
  sees Traefik's; rate limits then apply to everyone together. Setting
  `externalTrafficPolicy: Local` on Traefik's service keeps the address.
- The Ingress has no host and no TLS: an overlay for a real domain adds both.
