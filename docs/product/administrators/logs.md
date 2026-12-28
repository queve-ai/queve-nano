# Logs

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](https://github.com/queve-ai/queve-nano#documentation) links to the documentation of the
> latest release.

[VictoriaLogs](https://docs.victoriametrics.com/victorialogs/) keeps the logs of every service in one place, to search in them. To
follow only one, `./queve-nano logs <service>`.

## Search

It only listens on the machine itself, at <http://127.0.0.1:9428/select/vmui>. From your computer, open a tunnel
first, and then the same address:

```bash
ssh -L 9428:127.0.0.1:9428 you@ai.example.org
```

It has no users: whoever reaches its port reads everything. **Do not publish it.** The logs have names, emails and
addresses of people, and never what they ask or receive.

Some [searches](https://docs.victoriametrics.com/victorialogs/logsql/), with the time chosen at the top of the page:

| To see | Write |
|---|---|
| The errors of every service | `error or exception or fatal` |
| One service | `app_name:"litellm"` |
| Its errors | `app_name:"litellm" error` |
| What they say of a person | `"alice@example.org"` |
| Which service writes more | `* \| stats by (app_name) count()` |

## How long they are kept

30 days, or until they fill 2 GB. To change it, write `LOGS_RETENTION=7d` or `LOGS_SIZE=5GiB` in `.env`.

## What it does not have

- What a service writes before `logs` starts, for example after a restart of the machine: it is in
  `./queve-nano logs`, that has the last 100 MB of each service, until an upgrade creates it again.
- The logs of the [nodes](nodes.md), which stay on their machines.
- They are not in the copies of `./queve-nano backup`.
