# Run TicketDesk on Docker Desktop Kubernetes

This walkthrough runs one API replica and one PostgreSQL instance on a local Docker Desktop Kubernetes cluster. It uses the existing Dockerfile, a locally built API image, a Secret for database settings, and a persistent volume claim for PostgreSQL. This is an experimental local deployment.

Run commands from the repository root in a POSIX-compatible shell. Docker Desktop must be running Linux containers with Kubernetes enabled, and `kubectl` must be installed. Host-side Python and uv are not required for these steps. Kubernetes does not read `compose.yml` or your local `.env`.

The API Deployment explicitly sets `APP_ENVIRONMENT=local` and
`APP_RUNTIME=kubernetes`. After building the current image and deploying it,
`/health` should return `environment: "local"` and `runtime: "kubernetes"`
alongside title, version, and status. These are configured service labels, not
automatic detection or the environment of an individual ticket. Change
APP_ENVIRONMENT in the manifest when targeting a different deployment environment.
The health metadata change was verified by the owner in Docker Compose; its
Kubernetes manifest was parsed and checked locally but has not been applied or
verified on a cluster.

## Contents

- [Resources and connections](#resources-and-connections)
- [1. Check the cluster](#1-check-the-cluster)
- [2. Create database credentials](#2-create-database-credentials)
- [3. Request persistent storage](#3-request-persistent-storage)
- [4. Start PostgreSQL](#4-start-postgresql)
- [5. Give PostgreSQL a Service](#5-give-postgresql-a-service)
- [6. Build the API image](#6-build-the-api-image)
- [7. Start the API](#7-start-the-api)
- [8. Add the API Service and local access](#8-add-the-api-service-and-local-access)
- [9. Apply migrations](#9-apply-migrations)
- [10. Verify the workflow](#10-verify-the-workflow)
- [Stop, resume, or remove the environment](#stop-resume-or-remove-the-environment)
  - [Temporarily stop workloads and keep data](#temporarily-stop-workloads-and-keep-data)
  - [Remove workloads but retain the database](#remove-workloads-but-retain-the-database)
  - [Fully remove TicketDesk, including database data](#fully-remove-ticketdesk-including-database-data)
- [Verification status and next check](#verification-status-and-next-check)
- [Reference](#reference)

## Resources and connections

```text
localhost:8001 -- port-forward --> ticket-desk-api Service :8000
                                      |
                                  API Pod :8000
                                      |
                                postgres Service :5432
                                      |
                                PostgreSQL Pod :5432
                                      |
                                postgres-data PVC
```

| File | Resource | Purpose |
| --- | --- | --- |
| `api-deployment.yml` | Deployment `ticket-desk-api` | Runs the API image with one desired replica |
| `api-service.yml` | Service `ticket-desk-api` | Routes internal port 8000 to the API Pod |
| `postgres-deployment.yml` | Deployment `postgres` | Runs PostgreSQL 18 with one replica and persistent storage |
| `postgres-service.yml` | Service `postgres` | Gives PostgreSQL a stable hostname and port 5432 |
| `postgres-pvc.yml` | PersistentVolumeClaim `postgres-data` | Requests 1 GiB of database storage |

The Secret `ticket-desk-db` is created separately; credentials are not stored in these manifests. Filenames are organizational: Kubernetes identifies resources by their kind, namespace, and metadata name.

## 1. Check the cluster

```sh
kubectl config current-context
kubectl --context docker-desktop get nodes
kubectl --context docker-desktop get storageclass
```

Expect a `Ready` node and a default StorageClass. All commands below explicitly select `docker-desktop`, so they do not depend on your active context. They use that context's namespace; keep every resource in the same namespace. The walkthrough used `default`.

The verified cluster used the Docker runtime and the default `hostpath` StorageClass with immediate binding and reclaim policy `Delete`. Other cluster configurations may need a different storage class or an image-loading step.

## 2. Create database credentials

Replace the password placeholder before running this once:

```sh
kubectl --context docker-desktop create secret generic ticket-desk-db \
  --from-literal=DB_USER=ticket_desk \
  --from-literal=DB_PASSWORD='replace-with-your-local-password' \
  --from-literal=DB_NAME=ticket_desk
kubectl --context docker-desktop get secret ticket-desk-db
```

Expect an `Opaque` Secret with three data entries. The `get` command above does not display their values. The creation command may remain in shell history. If the Secret already exists, reuse it rather than rerunning creation.

The API imports the keys directly through `envFrom.secretRef`. PostgreSQL uses individual `secretKeyRef` mappings because its image expects `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB`. PostgreSQL initialization settings only create accounts and the database when storage is empty; changing the Secret later does not change an existing database password.

## 3. Request persistent storage

```sh
kubectl --context docker-desktop apply -f infrastructure/kubernetes/postgres-pvc.yml
kubectl --context docker-desktop get pvc postgres-data
```

On the verified cluster, expect `Bound`, capacity `1Gi`, and StorageClass `hostpath`. The manifest omits `storageClassName`, selecting the cluster default. `ReadWriteOnce` allows read/write mounting from one node; it does not enforce a single Pod. A class using delayed binding may leave the claim `Pending` until a Pod uses it.

The PVC keeps database storage separate from the Pod's lifetime. Deleting the PVC with the verified `Delete` reclaim policy can delete its backing data. Do not use `kubectl delete -f infrastructure/kubernetes/` as a routine shutdown: that includes the PVC. Local cluster storage is not a backup and should not be assumed to survive a Docker Desktop cluster reset.

## 4. Start PostgreSQL

```sh
kubectl --context docker-desktop apply -f infrastructure/kubernetes/postgres-deployment.yml
kubectl --context docker-desktop rollout status deployment/postgres --timeout=120s
kubectl --context docker-desktop logs deployment/postgres --tail=30
```

Look for `database system is ready to accept connections`. First initialization starts and stops a temporary database server before launching the final server; those shutdown messages are expected during initialization.

The Deployment's selector matches its Pod template label `app: postgres`. `replicas: 1` requests one Pod. `strategy: Recreate` stops the old Pod before its replacement during a Deployment update, avoiding rollout overlap on the database files. Keep PostgreSQL at one replica.

The Pod's `volumes` entry references `postgres-data`; the container's matching `volumeMounts` entry attaches it at `/var/lib/postgresql`. This is the mount location for the PostgreSQL 18 image, whose data directory is versioned beneath it. Initialization does not create TicketDesk's application tables.

## 5. Give PostgreSQL a Service

```sh
kubectl --context docker-desktop apply -f infrastructure/kubernetes/postgres-service.yml
kubectl --context docker-desktop get service postgres
kubectl --context docker-desktop get endpointslices -l kubernetes.io/service-name=postgres
```

Expect port `5432/TCP` and an EndpointSlice containing the database Pod's IP. The `ClusterIP` Service is internal to the cluster. Its selector finds Pods labeled `app: postgres`; its `port: 5432` routes to `targetPort: 5432` on those Pods. Callers in the same namespace can use hostname `postgres`, even after the Pod's IP changes. An endpoint confirms selection, not a successful database login.

## 6. Build the API image

```sh
docker build -t ticket-desk-api:dev-1 .
docker image ls ticket-desk-api:dev-1
```

The existing Dockerfile installs dependencies and starts Uvicorn on container port 8000. The final `.` supplies the repository as build context; `.dockerignore` excludes `.env`, private context, and other local files.

The API manifest references `ticket-desk-api:dev-1` with `imagePullPolicy: Never`. Kubernetes must find that image on its node; it will not download it from a registry. This worked with the verified Docker Desktop runtime. If a different cluster cannot see the image, load it into that cluster or use a registry and adjust the pull policy.

## 7. Start the API

```sh
kubectl --context docker-desktop apply -f infrastructure/kubernetes/api-deployment.yml
kubectl --context docker-desktop rollout status deployment/ticket-desk-api --timeout=120s
kubectl --context docker-desktop logs deployment/ticket-desk-api --tail=20
```

Expect `Application startup complete` and Uvicorn listening on port 8000. The Deployment requests one replica and selects `app: ticket-desk-api`. Its default rolling-update strategy may temporarily create a second API Pod during updates.

`DB_HOST=postgres` selects the database Service, and `DB_PORT="5432"` supplies the port as an environment string. `envFrom` imports the remaining three settings from the Secret. Declaring `containerPort` does not publish the application to your computer.

Neither Deployment currently defines readiness or liveness probes. A successful rollout confirms Kubernetes considers the containers available; it does not prove database connectivity or table availability. API startup and `/health` do not execute SQL.

## 8. Add the API Service and local access

```sh
kubectl --context docker-desktop apply -f infrastructure/kubernetes/api-service.yml
kubectl --context docker-desktop get endpointslices -l kubernetes.io/service-name=ticket-desk-api
kubectl --context docker-desktop port-forward service/ticket-desk-api 8001:8000
```

The Service selects `app: ticket-desk-api` and maps port 8000 to Pod port 8000. Keep the port-forward terminal running. Local port 8001 avoids the Compose application's port 8000.

Open <http://localhost:8001/health> and <http://localhost:8001/docs>. Stopping port-forward with Ctrl+C ends local access but leaves the workloads running. If the selected API Pod is replaced, restart port-forward.

## 9. Apply migrations

In a second terminal:

```sh
kubectl --context docker-desktop exec deployment/ticket-desk-api -- alembic upgrade head
kubectl --context docker-desktop exec deployment/ticket-desk-api -- alembic current
```

Alembic runs inside the API container using its database settings. Expect `f72c8e90d1ac (head)` with an image built from the current checkout. This includes the environment migration, which backfills older tickets to `local` and requires explicit environments for new tickets. An older `dev-1` image may contain only the initial migration; rebuild it from current source before a fresh deployment. For an existing deployment, use a new image tag in the manifest and roll it out so the Pod runs the updated image. Migrations are explicit; there is no migration Job or automatic startup migration.

## 10. Verify the workflow

Use Swagger UI at <http://localhost:8001/docs>:

1. Create a ticket with a title, actor, and environment (for example, `staging`); retain the returned ID.
2. Approve that ticket with an actor.
3. Close it with an actor and outcome `success`.
4. Retrieve it and check status `closed`, outcome `success`, and history containing `created`, `approved`, and `closed`.

This exercises the API-to-database path. The Kubernetes database is separate from Compose's `pgdata` volume and the disposable integration-test database; no existing tickets are copied automatically. The [development guide](../../docs/development.md#create-and-retrieve-tickets) curl examples use port 8000; substitute 8001 for this setup.

## Stop, resume, or remove the environment

These commands affect only TicketDesk resources in the namespace selected by the `docker-desktop` context. They do not remove the Docker Desktop Kubernetes cluster or the separate Compose environment. Stop the port-forward terminal with Ctrl+C first; stopping port-forward alone does not stop the Pods.

### Temporarily stop workloads and keep data

Scale the API down first, wait for its Pods to terminate, then stop PostgreSQL:

```sh
kubectl --context docker-desktop scale deployment/ticket-desk-api --replicas=0
kubectl --context docker-desktop wait --for=delete pod -l app=ticket-desk-api --timeout=120s
kubectl --context docker-desktop scale deployment/postgres --replicas=0
kubectl --context docker-desktop wait --for=delete pod -l app=postgres --timeout=120s
kubectl --context docker-desktop get deployments ticket-desk-api postgres
kubectl --context docker-desktop get pvc postgres-data
```

Expect both Deployments at `0/0` and the PVC still `Bound`. If a wait reports no matching resources, check that the relevant Pods are already gone. Scaling to zero retains Deployments, Services, the Secret, and database storage. Deleting an individual Pod would not stop the workload: its Deployment would create a replacement. [Kubernetes scaling documentation](https://kubernetes.io/docs/tasks/run-application/scale-deployment/)

Resume PostgreSQL before the API:

```sh
kubectl --context docker-desktop scale deployment/postgres --replicas=1
kubectl --context docker-desktop rollout status deployment/postgres --timeout=120s
kubectl --context docker-desktop logs deployment/postgres --tail=20
```

Confirm the database logs report readiness, then run:

```sh
kubectl --context docker-desktop scale deployment/ticket-desk-api --replicas=1
kubectl --context docker-desktop rollout status deployment/ticket-desk-api --timeout=120s
kubectl --context docker-desktop port-forward service/ticket-desk-api 8001:8000
```

Existing tables and tickets remain on the PVC; an unchanged application does not need migrations reapplied just because it was stopped. Scaling changes the live resources, not the YAML files. Applying the Deployment manifests again restores their declared `replicas: 1`.

### Remove workloads but retain the database

To remove the Deployments and Services while keeping storage and credentials:

```sh
kubectl --context docker-desktop delete deployment ticket-desk-api --ignore-not-found
kubectl --context docker-desktop wait --for=delete pod -l app=ticket-desk-api --timeout=120s
kubectl --context docker-desktop delete deployment postgres --ignore-not-found
kubectl --context docker-desktop wait --for=delete pod -l app=postgres --timeout=120s
kubectl --context docker-desktop delete service ticket-desk-api postgres --ignore-not-found
kubectl --context docker-desktop get pvc postgres-data
kubectl --context docker-desktop get secret ticket-desk-db
```

Waits may report no matching resources if deletion has already finished. Keep both the PVC and the Secret so the retained database can be reopened with its original credentials. Recreate the workloads using steps 4-8 above, reusing the existing PVC and Secret. Rebuild the API image first if it is no longer available locally.

### Fully remove TicketDesk, including database data

**Destructive: deleting `postgres-data` with the verified Delete reclaim policy removes its backing storage and tickets. Export any data you want to keep before proceeding.** This cannot be undone by reapplying the manifests. [Kubernetes reclaim policies](https://kubernetes.io/docs/concepts/storage/persistent-volumes/#reclaiming)

First complete the workload-removal steps above and verify the API and PostgreSQL Pods are gone. Then explicitly delete the retained resources:

```sh
kubectl --context docker-desktop delete pvc postgres-data
kubectl --context docker-desktop delete secret ticket-desk-db
```

This leaves the Kubernetes cluster, local container images, and repository files intact. A fresh setup requires creating the Secret again, applying the manifests, and running migrations against the new empty database. Avoid a Docker Desktop cluster reset for application cleanup: it affects other workloads and may destroy their storage too.

These shutdown/removal procedures are documented instructions; they have not been executed or validated end to end in this walkthrough.

## Verification status and next check

On November 28, 2026, cluster checks confirmed the Secret existed, the PVC was bound, both Deployments had one running Pod, PostgreSQL accepted connections, and its Service selected the Pod. The user confirmed local API access, migration execution, and the create/approve/close/retrieve workflow. This manual verification predates the environment field and is separate from the automated test suite. The environment changes have not been reverified on Kubernetes.

Persistence across PostgreSQL Pod replacement has not yet been tested. The next proposed check is to retain a ticket ID, deliberately replace the database Pod, wait for PostgreSQL to return, and retrieve the same ticket. That check has not been performed as part of this documentation update.

## Reference

- [Kubernetes Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Kubernetes Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Persistent volumes and claims](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Container image pull policies](https://kubernetes.io/docs/concepts/containers/images/#image-pull-policy)
- [PostgreSQL official image](https://hub.docker.com/_/postgres)
