# Alerts

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

**It needs `MONITORING=yes`** in `.env`: see [the modules](editions.md#the-optional-modules).

The platform writes to you when something fails, and again when it is solved. They come from
[Grafana](dashboards.md), where they are also in **Alerting**.

| Alert | When |
|---|---|
| **A service does not answer** | For 5 minutes: the chat, the sign-in, the pages, the gateway or the engine of this machine |
| **The disk is almost full** | Less than 10 % of the disk of Docker is free |
| **The certificate expires soon** | In less than a week, and nothing has renewed it |
| **Many requests fail** | More than 10 % in 10 minutes, and more than 10, by a failure of the platform or of an engine |
| **A node has gone away** | For 10 minutes, without a pause, out of its hours or taken by its owner |

What to do with each one is in [Troubleshooting](troubleshooting.md).

## Choose who receives them

By default, nobody. Write it in `.env`, and run `./queve-nano start`. The installation also asks for it.

By email:

```bash
ALERTS=email
ALERTS_TO=admin@example.org
SMTP_HOST=smtp.example.org:587
SMTP_FROM=ai@example.org
SMTP_USER=platform
SMTP_PASSWORD='...'
```

- For several people, separate their addresses with `;`.
- Leave `SMTP_USER` empty if the server does not ask for one.

By a webhook, with `ALERTS` one of `slack`, `teams`, `discord`, `googlechat`, or `webhook` for any other program,
that receives the [JSON of Grafana](https://grafana.com/docs/grafana/latest/alerting/configure-notifications/manage-contact-points/integrations/webhook-notifier/):

```bash
ALERTS=slack
ALERTS_TO=https://hooks.slack.com/services/...
```

They say which service, node or disk it is, and have neither people nor content.

To check that they arrive, stop a service, `docker compose stop keycloak`, wait some 7 minutes, and start it
again with `./queve-nano start`. Nobody can sign in meanwhile.

## If the whole machine stops

Then nobody can send an alert from it. Ask for `/healthz` in the address of the platform from another place,
with any program that watches web pages: it answers 200 if the platform works.
