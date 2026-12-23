# k3s

The same stack as `docker-compose.yml`, monitoring included, as Kustomize manifests for k3s (a
lightweight Kubernetes distribution).

## Layout

```
infra/kustomization.yaml     ConfigMaps from infra/ files: nginx, Postgres init, RabbitMQ, Prometheus, Grafana
k3s/base/                    namespace famtasks, workloads, services, Ingress
  config.env                 non-secret settings (the names of .env)
  services/<name>.yaml       Deployment + Service of a Python service: image and its own env
  services/python-service.yaml   what all of them share, applied as a patch: init containers, probes, security, common env
  gateway/                   nginx Deployment and the cluster's upstreams.conf
  monitoring/                Prometheus, Grafana, Postgres and nginx exporters
k3s/overlays/local/          local cluster: secrets from secrets.env (gitignored), images famtasks/*:dev,
                             Grafana, Prometheus and the RabbitMQ UI on *.localhost
k3s/overlays/prod/           a server: images from GHCR, famtasks.app over HTTPS
k3s/cert-manager/            the Let's Encrypt issuer, applied once per cluster
```

| Compose | Kubernetes |
|---|---|
| `postgres`, `rabbitmq` with volumes | StatefulSets with a PersistentVolumeClaim each (k3s `local-path`) |
| `rabbitmq-init` (one-shot) | init container `rabbitmq-topology` in each Python service (the import is idempotent) |
| `depends_on: service_healthy` | init container `wait-for-postgres`, then probes |
| Dockerfile `HEALTHCHECK` | `startupProbe` and `livenessProbe` on `/health`, `readinessProbe` on `/ready` |
| `nginx` on port 80 | Traefik Ingress → the same nginx gateway → services |
| `.env` | ConfigMap `famtasks-config` + Secret `famtasks-secrets` |
| Prometheus, Grafana, RabbitMQ UI on 127.0.0.1 ports | locally on `*.localhost` (Ingress of the local overlay); on a server not exposed, `make k3s-prometheus`, `make k3s-grafana` (port-forward) |

The gateway stays behind Traefik so routing, the common error format, rate limits, security
headers and the hidden iCal token are configured once (`infra/nginx`). Only the resolver and
service addresses differ: `infra/nginx/snippets/upstreams.conf` for Compose,
`k3s/base/gateway/upstreams.conf` for the cluster.

## Run locally (k3d)

[k3d](https://k3d.io) runs k3s in Docker, so it works with Docker Desktop on Windows too.
Requirements: Docker, `kubectl`, `k3d`, `make`. Port 80 must be free (stop Compose first, or
pass `K3S_HTTP_PORT=8080`).

```bash
make k3s             # everything: creates the cluster (or starts it), builds and imports images, applies, waits
make smoke
```

`make k3s` runs `k3s-cluster` (k3d cluster "famtasks", Traefik on localhost:80) when there is no
cluster, then `k3s-images` (build with Compose, frontend without mocks, import into the
cluster) and `k3s-up` (creates `secrets.env` from the example if missing, local only; applies;
waits), and prints the addresses:

| | |
|---|---|
| App | http://localhost |
| Grafana | http://grafana.localhost (admin, `GRAFANA_ADMIN_PASSWORD`) |
| Prometheus | http://prometheus.localhost |
| RabbitMQ UI | http://rabbitmq.localhost (famtasks, `RABBITMQ_PASSWORD`) |

Passwords are in `k3s/overlays/local/secrets.env`. Browsers resolve `*.localhost` to 127.0.0.1
without a hosts entry.

| Keeps the data | Drops it |
|---|---|
| `make k3s-stop`, `make k3s-start` (waits until ready) | `make k3s-down`: the namespace with its volumes, the database starts empty |
| `make k3s` or `make k3s-up` again: applies only what changed | `make k3s-delete-cluster`: the whole cluster |

After code changes: `make k3s-images`, then `kubectl -n famtasks rollout restart
deployment/<name>` (the tag `dev` does not change, so Kubernetes does not see a new image by
itself).

The cluster's API is on `127.0.0.1:6550` (`K3S_API_PORT`). Without an explicit address k3d on
Windows writes `host.docker.internal` into kubeconfig, and kubectl may time out on it. For a
cluster created without it: `kubectl config set-cluster k3d-famtasks --server=https://127.0.0.1:<port>`,
the port from `docker ps` (`k3d-famtasks-serverlb`, the one mapped to 6443).

On a k3s server instead of k3d, import the images with
`docker save famtasks/<name>:dev | sudo k3s ctr images import -` and run `make k3s-up`.

## Monitoring

`infra/prometheus` and `infra/grafana` are used unchanged: the scrape targets are short names
(`user-service:8000`, `nginx-exporter:9113`), and the Services in the namespace have the same
names as in Compose. Prometheus keeps 15 days in its own volume; Grafana has no volume, as its
datasource and dashboard come from files. Locally they are on `*.localhost` (above); on a
server `make k3s-grafana` opens Grafana on http://localhost:3000 and `make k3s-prometheus`
Prometheus on http://localhost:9090 by port-forward. CI checks that every target is up
(`scripts/check-prometheus-targets.sh`).

## Images (GHCR)

`.github/workflows/images.yml` builds the four services and the frontend (without mocks) on every
push to `main` and pushes them as `ghcr.io/ifaalk/famtasks/<name>`, tagged `latest` and
`sha-<commit>`. New packages are private: make them public in the package settings on GitHub,
or give the cluster a token with `read:packages`:

```bash
kubectl -n famtasks create secret docker-registry ghcr \
  --docker-server=ghcr.io --docker-username=<github user> --docker-password=<token>
```

The prod overlay points the namespace's default service account at this secret.

## Production (k3s server)

A server with k3s and the DNS record of `famtasks.app` pointing at it (for another domain,
change it in `k3s/overlays/prod`: the configmap literals and `ingress.yaml`):

```bash
# once per cluster: cert-manager and the Let's Encrypt issuer
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/latest/download/cert-manager.yaml
kubectl apply -f k3s/cert-manager/cluster-issuer.yaml

cp k3s/overlays/prod/secrets.env.example k3s/overlays/prod/secrets.env   # and set real values
make k3s-up K3S_OVERLAY=k3s/overlays/prod
```

TLS ends at Traefik: cert-manager answers the HTTP-01 challenge through it and stores the
certificate in `famtasks-tls`; the Traefik middleware `redirect-https` sends plain HTTP to HTTPS.
Inside the cluster traffic stays HTTP. `PUBLIC_BASE_URL` is `https://famtasks.app`, so cookies
are `Secure` and the iCal links use HTTPS.

## Replicas

Everything runs as one replica:

- collab-service keeps WebSocket connections in the process and is replaced with `Recreate`
  (see [realtime.md](realtime.md));
- nginx counts rate limits per pod, so a second replica doubles them;
- each Python service applies migrations when it starts, so replicas would race on the first
  start. Scaling user, task or calendar service needs migrations as a separate Job.

## Notes

- Postgres creates the service roles from `secrets.env` on its first start only. After changing
  a password, delete the volume: `kubectl -n famtasks delete pvc data-postgres-0`.
- k3s puts client traffic through a load balancer that hides the client address, so nginx
  sees Traefik's; rate limits then apply to everyone together. Setting
  `externalTrafficPolicy: Local` on Traefik's service keeps the address.
- The base Ingress has no host and no TLS, so the local cluster answers on any name; the prod
  overlay adds both.
