# Local Keycloak setup

[Project overview](../README.md) | [Development guide](development.md)

This guide recreates the local identity setup on a fresh clone using Keycloak
26.8.3. Compose starts Keycloak and its database; realm and client configuration
is currently manual. No realm import file is committed or mounted by Compose.

Keycloak setup does not yet secure Ticket Desk. API token validation, application
user mapping, permissions, and CLI login are not implemented. Existing ticket
endpoints still accept unverified actor labels.

## Services and storage

| Service | Responsibility | Host access | Volume |
| --- | --- | --- | --- |
| `ticket-desk-api` | Ticket API | `http://localhost:8000` | None |
| `ticket-desk-db` | Application data, managed by Alembic | `127.0.0.1:5432` | `pgdata` |
| `keycloak` | Authentication and identity management | `http://localhost:8080` | None |
| `keycloak-db` | Keycloak data, schema managed by Keycloak | Internal network only | `keycloak-pgdata` |

Both database containers listen on port 5432 internally. Keycloak connects to
`keycloak-db:5432`; the API must connect to `ticket-desk-db:5432`.
If upgrading from the old service names, change the API's Compose `DB_HOST`
from `db` to `ticket-desk-db`. Keep the existing `pgdata` volume name to retain
application data.

The realm, users, passwords, clients, and mappers persist in `keycloak-pgdata`.
They are not stored in the Git repository and do not accompany a fresh clone.

## 1. Start the identity services

Install Docker with Compose, using Linux containers. Run commands from the
repository root. If `.env` does not exist, copy `.env.example` to `.env` using
your editor, file manager, or shell. Preserve any existing `.env`.
Set private, nonempty values for these variables:

| Variable | Purpose |
| --- | --- |
| `DB_PASSWORD` | Ticket Desk database password |
| `KEYCLOAK_DB_PASSWORD` | Password for Keycloak's dedicated PostgreSQL user |
| `KEYCLOAK_ADMIN_PASSWORD` | Password used to create the initial Keycloak administrator |

Use different passwords for the database and administrator. Commit only
placeholders in `.env.example`, never the real `.env`.

```sh
docker compose config --quiet
docker compose up -d keycloak
docker compose logs -f keycloak
```

Compose starts `keycloak-db` first and waits for its database health check.
Wait for Keycloak to finish startup, then open <http://localhost:8080> and sign
in to the Admin Console as `admin` with `KEYCLOAK_ADMIN_PASSWORD`.
Stopping log following with Ctrl+C leaves the containers running.

The Compose configuration uses `start-dev` and localhost HTTP for local
development. `KC_HOSTNAME=http://localhost:8080` fixes the public identity URL.
Use that hostname consistently in the browser.

## 2. Create the realm

A realm isolates users, registered applications (clients), and authentication
settings. The built-in `master` realm administers Keycloak; Ticket Desk uses its
own realm in the same Keycloak database.

1. Open **Manage realms → Create realm**.
2. Set **Realm name** to `ticket-desk` and leave it enabled.
3. Click **Create**.
4. Confirm the current realm is `ticket-desk` before continuing.

## 3. Create a test user

1. Open **Users → Create new user**.
2. Enter a username, for example `lior`, and complete the profile fields.
3. Click **Create**, then open **Credentials → Set password**.
4. Choose a local test password, turn **Temporary** off, and save.
5. In a private browser window, visit
   <http://localhost:8080/realms/ticket-desk/account/> and sign in as this user.

This checks user login separately from the administrator session. Each developer
creates their own test credentials; no shared test password is required.

## 4. Register the API client

Open **Clients → Create client**:

| Field | Value |
| --- | --- |
| Client type | `OpenID Connect` |
| Client ID | `ticket-desk-api` |
| Name | `Ticket Desk API` |

On **Capability config**, set:

| Setting | Value |
| --- | --- |
| Client authentication | On |
| Authorization | Off |
| Standard flow | Off |
| Direct access grants | Off |
| Implicit flow | Off |
| Service accounts roles | Off |
| All other authentication flows | Off |

Leave Root URL, Home URL, redirect URIs, post logout redirect URIs, and Web
origins empty, then save. Keep the client enabled.

This client identifies the API as a token audience. Planned local JWT validation
uses public signing keys, so it does not need this client's secret. Application
permissions will live in Ticket Desk rather than Keycloak Authorization Services.

## 5. Register the CLI client

Create another OpenID Connect client with ID `ticket-desk-cli` and name
`Ticket Desk CLI`.

| Capability | Value |
| --- | --- |
| Client authentication | Off |
| Authorization | Off |
| Standard flow | On |
| All other authentication flows | Off |
| Require PKCE | On |
| PKCE Method | `S256` |

In Keycloak 26.8, PKCE is under **Settings → Capability config**. Older guides
place it under Advanced using the longer label "Proof Key for Code Exchange
Code Challenge Method". If necessary, configure PKCE after saving the client.

Set **Valid redirect URIs** to `http://127.0.0.1`. Leave Root URL, Home URL,
post logout redirect URIs, and Web origins empty. Save.

Keycloak supports this loopback redirect for native applications with a dynamic
local port. The future CLI will listen temporarily on loopback to receive the
authorization callback and use authorization code flow with PKCE. It is a public
client and will not store a client secret. CLI login is not implemented yet.

## 6. Add the API audience to CLI access tokens

The mapper belongs to the **CLI client**, which requests tokens.

1. Open **Clients → ticket-desk-cli → Client scopes**.
2. Select **ticket-desk-cli-dedicated**, then **Mappers**.
3. Choose **Configure a new mapper**, or **Add mapper → By configuration**.
4. Select **Audience** and configure:

| Field | Value |
| --- | --- |
| Name | `ticket-desk-api-audience` |
| Included Client Audience | `ticket-desk-api` |
| Included Custom Audience | Empty |
| Add to access token | On |
| Add to ID token | Off |

Save. This adds the intended API recipient to the access token; it does not
grant ticket permissions.

## 7. Verify the token configuration

Open **Clients → ticket-desk-cli → Client scopes → Evaluate**, select the test
user, and open **Generated access token**. Leave any audience override empty
when evaluating the planned authorization code flow.

Check these claims:

| Claim | Expected value |
| --- | --- |
| `iss` | `http://localhost:8080/realms/ticket-desk` |
| `azp` | `ticket-desk-cli` |
| `aud` | Contains `ticket-desk-api` |
| `sub` | Nonempty stable identifier for the selected user |

An audience array such as `["ticket-desk-api", "account"]` is valid.
If `aud` only contains `account`:

1. Check that `azp` is `ticket-desk-cli`.
2. Under **Evaluate → Effective protocol mappers**, look for
   `ticket-desk-api-audience`.
3. If missing, attach the mapper to **ticket-desk-cli-dedicated** as described
   above. A mapper on the API client or an unassigned client scope does not apply.
4. If present, check its selected audience, **Add to access token**, and that
   the API client remains enabled. Save and regenerate the preview.

The project owner verified realm login and the corrected audience mapping in
the local console during setup. This is manual verification of configuration;
the preview does not test an actual CLI authorization-code exchange or API
signature validation. A fresh-clone run of this guide has not yet been verified.

## Restarting and reproducing the setup

`docker compose stop keycloak keycloak-db` stops the identity services.
`docker compose up -d keycloak` starts them again with the saved configuration.
`docker compose down` removes the stack's containers but retains named volumes.
Avoid `docker compose down --volumes` unless deliberately discarding both
application and identity data.

Changing initialization passwords in `.env` does not rotate credentials already
stored in an initialized database or reset an existing Keycloak administrator.

For now, a new developer follows this guide once; later restarts use the volume.
The planned reproducibility improvement is a reviewed, versioned realm import
containing clients, PKCE settings, and the audience mapper, with no real users,
passwords, or client secrets. Compose would mount it under
`/opt/keycloak/data/import` and start Keycloak with `--import-realm`.
This is not configured yet. Startup import skips an existing realm, so it would
bootstrap fresh installations rather than automatically update existing ones.

## Planned API connection settings

These proposed settings are not implemented or required to run the current API:

| Setting | API on host | API in Compose |
| --- | --- | --- |
| `AUTH_ISSUER` | `http://localhost:8080/realms/ticket-desk` | Same public issuer |
| `AUTH_AUDIENCE` | `ticket-desk-api` | Same audience |
| `AUTH_JWKS_URL` | `http://localhost:8080/realms/ticket-desk/protocol/openid-connect/certs` | `http://keycloak:8080/realms/ticket-desk/protocol/openid-connect/certs` |

The issuer must match the token exactly. The JWKS URL is a network location for
public signing keys; inside the API container, localhost refers to the API
container itself, so key retrieval uses the Keycloak service name.

## References

- [Keycloak container configuration](https://www.keycloak.org/server/containers)
- [Realm and user setup](https://www.keycloak.org/getting-started/getting-started-docker)
- [Client settings and audience mapping](https://www.keycloak.org/docs/26.8.1/server_admin/)
- [Native application redirect URIs](https://www.keycloak.org/securing-apps/oidc-layers)
- [Realm import behavior](https://www.keycloak.org/server/importExport)
