# Design

## Context

LibreChat 0.8 needs a database with the protocol of MongoDB, and its OpenID Connect
library rejects any address without HTTPS, with no option to allow it.

## Decisions

- **FerretDB instead of MongoDB.** The licence of MongoDB (SSPL) is not open source,
  and NFR-02 asks for open source only. FerretDB has the Apache License 2.0, stores
  the data in PostgreSQL with the DocumentDB extension (MIT), and LibreChat has a
  compatibility test suite for it. It needs its own PostgreSQL image, with the
  extension.
- **HTTPS in development too**, with the certificate authority of Caddy. The browser
  shows a warning. The address is an IP and not `localhost`, because LibreChat asks
  browsers to remember that the site needs HTTPS, which would affect other projects.
- **The chat talks to Keycloak over HTTPS inside the network of containers**, with a
  self-signed certificate created on the first start. Using the public address would
  need the containers to resolve it, and to trust its certificate.
- **The person is the end user of LiteLLM**, identified by email in a header that the
  chat adds. The budget is the default one for end users, `personal`.
- **Caddy attributes the requests made with a key to the end user `api`.** Otherwise
  anyone with a key could write the email of another person in the field `user` and
  spend their budget. The header has priority over the body. `api` has a budget
  without limits, because each key already has its own.
- **The chat does not retry.** Its library retries the error of an exhausted budget
  (422) for minutes before showing it, and the gateway already retries.
- **More sign-ins per address.** LibreChat allows seven every five minutes, too few
  for an organization behind one address. The external provider checks the passwords.

## Risks / Trade-offs

- FerretDB has had few releases lately. The protocol is standard: DocumentDB has its
  own gateway, and the history can be moved to it.
- The `user` field of API requests is ignored, so an application cannot break down
  its spend by its own users.
- Anyone with the key of the chat could spend in the name of others. It is only in
  the environment of the chat container.
