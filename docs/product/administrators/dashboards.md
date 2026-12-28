# Dashboards

At `/grafana` in the address of the platform, [Grafana](https://grafana.com/oss/grafana/) shows how the
platform is and how it has been. They are for the administrators. They do not
need a tunnel to the machine, because they are in the public address, but only who has permission enters:

- In the Models API Edition, only `admin`, with the `GRAFANA_ADMIN_PASSWORD` of `.env`.
- In the Web Admin Edition and the AI Services Edition, each one with the account of the organization, if an administrator has given
  them a role.

## Who sees them

**A user without a role cannot enter**, although their account is right. There are two roles:

| Role | For whom |
|---|---|
| `admin` | The administrators |
| `viewer` | Users who are not administrators, and need to know how much the platform is used |

To give one, open [the console of Keycloak](operate.md#administration), realm *queve-nano*: **Users**, the user,
**Role mapping**, **Assign role**, **Realm roles**. The user has to have signed in once, and to enter in Grafana
again. Taking it away stops them the next time that they enter, 30 days later at most: to do it now, restart the
service, `docker compose restart grafana`.

Both roles see the same and only read, and there are **neither users, nor keys, nor projects, nor content** in the metrics.

## What they show

![The dashboard of the platform, with the requests, the tokens and the time of each answer](../images/dashboards.png)

| Part | What to look at |
|---|---|
| **Now** | If the gateway works, how many nodes can be used, and how many requests of batches wait |
| **Models** | Requests, errors, tokens and time of each model |
| **Engines** | How many requests each engine has, and how many wait: if some always do, the model needs another node |
| **Batches** | How many requests of batches run, and how many the platform allows: see [the real numbers](batches.md#see-the-real-numbers) |
| **Nodes** | Since when each node can be used, or cannot |

The usage of each project is not here: it is in [LiteLLM](operate.md#administration), or in the page of the project.

## Your own dashboards

The one of the platform is a file, and each version can change it. Grafana does not store others: import that
[file](https://github.com/queve-ai/queve-nano/blob/main/editions/models-api/monitoring/grafana/platform.json) in a Grafana of yours, with [Prometheus](https://prometheus.io) as its source.
