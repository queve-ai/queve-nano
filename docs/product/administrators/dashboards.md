# Dashboards

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](https://github.com/queve-ai/queve-nano#documentation) links to the documentation of the
> latest release.

At `/grafana` in the address of the platform, [Grafana](https://grafana.com/docs/grafana/latest/) shows how the
platform is and how it has been. People sign in as in the rest of it. With the [edition](editions.md) *Models API*,
only the administrator enters: `admin`, with the `GRAFANA_ADMIN_PASSWORD` of `.env`.

## Who sees them

Only whoever has one of these roles. Everybody else is rejected:

| Role | For whom |
|---|---|
| `admin` | Who operates the platform |
| `viewer` | Who only needs to know how much it is used |

To give one, open [the console of Keycloak](operate.md#administration), realm `nano`: **Users**, the person,
**Role mapping**, **Assign role**, **Realm roles**. The person has to have signed in once, and to enter in Grafana
again. Taking it away stops them the next time that they enter, 30 days later at most: to do it now, restart the
service, `docker compose restart grafana`.

Both roles only read, and there are **neither people, nor keys, nor projects, nor content** in the metrics.

## What they show

![The dashboard of the platform, with the requests, the tokens and the time of each answer](../images/dashboards.png)

| Part | What to look at |
|---|---|
| **Now** | If the gateway works, how many nodes can be used, and how many requests of batches wait |
| **Models** | Requests, errors, tokens and time of each model |
| **Engines** | How many requests each engine has, and how many wait: if some always do, the model needs another node |
| **Nodes** | Since when each node can be used, or cannot |

The usage of each project is not here: it is in [LiteLLM](operate.md#administration), or in the page of the project.

## Your own dashboards

The one of the platform is a file, and each version can change it. Grafana does not store others: import that
[file](https://github.com/queve-ai/queve-nano/blob/main/layers/models/monitoring/grafana/platform.json) in a Grafana of yours, with Prometheus as its source.
