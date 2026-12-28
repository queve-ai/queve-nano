# Configuration

The options are at the beginning of `.env`, in the directory of the installation, each one explained. Change what you need and
run `./queve-nano start`: it checks them, and does not change anything if one is wrong. For example, `BASE_URL` changes the
address of the platform.

- After the options are the generated secrets. **Keep a copy of `.env` in a safe place**:
  without them the data cannot be read. Do not change them.
- `compose.yaml` is the platform, and each upgrade writes it again. Your own changes go in a
  `compose.override.yaml`.
- `DEPLOYMENT` cannot change.
- `PERSONAL_BUDGET` only changes the budget of whoever has the previous default.

## Change the edition

Write another one in `EDITION`, `models-api`, `web-admin` or `ai-services`, and run `./queve-nano start`. The other services go
on, except for some seconds without an answer, because the entry changes.

- **Going to a smaller edition does not delete any data.** If you choose the larger one again, everything comes back.
- **From *Models API* to *Web admin***, the teams and the keys that you had still work. The page only shows a project to the
  users who are members of it with their account.

## Who helps the users

Every platform has a page, `/help`, that says [what users have and if their key works](../users/README.md#start-here). Send them its address. It is public, and needs no
account.

`CONTACT` is who they can ask, and the page shows it. It is an email, or the address of a page, such as the one where your organization receives questions:

```bash
CONTACT=ai-support@example.org
```

Without it, the page only says to ask the administrator.

## Hours and holidays

You can choose at which hours a [node](look-after-nodes.md#hours-of-a-node) is used, and at which ones the [batches](batches.md#when-they-wait) wait. These two
options are for both:

| Option | Default | What it is |
|---|---|---|
| `TIMEZONE` | `UTC` | The time zone of those hours, such as `Europe/Paris` |
| `HOLIDAYS` | None | Days that count as a Sunday: `2026-12-25, 2027-08-01/2027-08-31` |

## Turn off what you do not use

**Everything that an edition has is on**, and the rest of this documentation supposes it. You do not need to change anything. If you
want to save memory, or to have fewer services to look after, write `no` in one of these options, and run `./queve-nano start`:

| Option | What stops working | Memory that you save, about |
|---|---|---|
| `BATCHES` | The [batches](batches.md): requests that can wait, and images, speech, music, transcription and video | 50 MB |
| `NODES` | **All the [nodes](nodes.md)**: the platform cannot use the GPUs of other machines | 190 MB |
| `MANAGED_NODES` | **Only one of the two kinds of node**: the machines where an administrator chooses and starts the engine [from the platform](nodes.md#managed-from-the-platform). The ones where [their owner starts it](nodes.md#with-the-engine-of-its-owner) go on working | 140 MB, already in the ones of `NODES` |
| `MONITORING` | **All the monitoring**: the metrics, the [dashboards](dashboards.md), the [alerts](alerts.md) and the search in the [logs](logs.md) | 310 MB |
| `LOGS` | **Only the search in the [logs](logs.md)** of every service. The rest of the monitoring goes on | 20 MB, already in the ones of `MONITORING` |
| `CHAT` | The [web chat](../users/chat.md) | 710 MB |

`MANAGED_NODES` is a part of `NODES`, and `LOGS`, of `MONITORING`: turning off the whole also turns off its part. The data is kept, and
comes back if you write `yes` again.

When installing, they are also parameters, such as `--nodes no`.

> [!IMPORTANT]
> Turning off the chat **does not delete the conversations**. To delete them for good, run
> `docker volume rm queve-nano_documentdb` after `./queve-nano start`.
