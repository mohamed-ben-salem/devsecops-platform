# Souk Tounes on kind (T02 / PDS-003)

Kubernetes manifests for the three demo microservices, built for a local kind/k3s cluster.

## Build images

Build context is `product/demo-app/services`:

```sh
docker build -f product/demo-app/services/web-gateway/Dockerfile -t pds/web-gateway:latest product/demo-app/services
docker build -f product/demo-app/services/orders-api/Dockerfile -t pds/orders-api:1.0.0 product/demo-app/services
docker build -f product/demo-app/services/payments/Dockerfile -t pds/payments:1.0.0 product/demo-app/services
```

Load them into kind, then deploy:

```sh
kind load docker-image pds/web-gateway:latest pds/orders-api:1.0.0 pds/payments:1.0.0
kubectl apply -k product/demo-app/k8s
kubectl -n souk-tounes get pods,svc
```

The UI is exposed on `http://localhost:30080` (kind port mapping for node port `30080`).

## Service exposure (must match `product/demo-app/asset-context.yaml`)

| Service | Exposure | Criticality | Reachable | Kubernetes Service |
|---|---|---|---|---|
| `web-gateway` | `internet` | 4 | true | NodePort 30080 |
| `orders-api` | `internal` | 4 | true | NodePort 30082 (intentional flaw; should be ClusterIP) |
| `payments` | `internal` | 5 | true | ClusterIP (orders-api only) |

Exposure and criticality are declared as labels/annotations (`pds015.io/exposure`,
`pds015.io/criticality`, `pds015.io/reachable`) on each Deployment and Service.
`orders-api` is intentionally exposed with a NodePort (`K8S-04`) even though its declared
exposure is `internal`; that misconfiguration is registered in `product/demo-app/injected-flaws.yaml`.

## Intentional misconfigurations

All Docker/Kubernetes flaws (`K8S-01`..`K8S-08`, `DOCK-01`) are listed with exact file and
line in `product/demo-app/injected-flaws.yaml`, which is the ground truth for the evaluation.
