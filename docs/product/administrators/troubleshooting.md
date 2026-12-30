# Troubleshooting

For you, and for a coding agent that helps you. Everything is written in the directory of the installation,
where `docker compose` finds its files. What each service is for is in [The services](services.md).

## 1. What is running

```bash
docker compose ps --all --format 'table {{.Service}}\t{{.Status}}\t{{.ExitCode}}'
```

| It says | It means |
|---|---|
| `Up … (healthy)` | It works |
| `Up …`, without health | It runs, and does not have a check. It is normal in `tunnel` |
| `Up … (unhealthy)` | It runs, and does not answer: look at its logs |
| `Up … (health: starting)` | Wait. An engine that loads a large model takes minutes |
| `Restarting` | It fails when it starts, again and again: look at its logs |
| `Exited (0)` | Normal in `certificate`, `identity`, `chat-key`, `chat-address` and the ones that end in `-database`, which only prepare something |
| `Exited`, with another number | It failed. `137` is usually lack of memory |
| `Created` | It waits for another one that is not ready: look for that one |

If several fail, start with the first of this list, because the others depend on it: `postgres`,
`litellm`, `keycloak`, `web`, `chat`, `caddy`.

## 2. What it says

```bash
docker compose logs --since 15m --no-color litellm
docker compose logs --since 15m --no-color | grep -iE 'error|fatal|exception'
docker compose logs --follow --tail 50 chat litellm
```

The first one is for one service, the second one looks for errors in all of them, and the third one follows
two of them while you repeat what fails.

An error in the logs is not always a problem. These are normal:

- `chat`: `Forbidden: Insufficient permissions` for web search, files, agents or code, which are disabled.
- `litellm`: `409` and `already exists`, when a user signs in again.

## 3. Its health

```bash
docker inspect --format '{{json .State.Health}}' "$(docker compose ps --quiet litellm)"
docker stats --no-stream
df --human-readable /var/lib/docker
docker system df
```

They show the last checks of a service and what each one said; the memory and the processor of each one; and
the disk. To see if something ran out of memory:

```bash
docker inspect --format '{{.State.OOMKilled}} {{.RestartCount}}' "$(docker compose ps --all --quiet chat)"
```

## 4. Where a request stops

Try from the inside to the outside. The first step that fails is the one to look at:

```bash
. ./.env
# The gateway and its models
curl http://127.0.0.1:4000/v1/models -H "Authorization: Bearer $LITELLM_MASTER_KEY"
# A model
curl http://127.0.0.1:4000/v1/chat/completions -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model": "llm-chat", "max_tokens": 5, "messages": [{"role": "user", "content": "Hello"}]}'
# The entry, as people see it
curl --include "$BASE_URL/healthz"
```

Add `--insecure` to the last one if the certificate is the internal one.

## Frequent problems

| What happens | Look at | Usual reason |
|---|---|---|
| The address does not open | `caddy` | The port is taken, the name does not point to this machine, or the certificate could not be obtained |
| It is not possible to sign in | `keycloak`, and `chat` or `web` | The redirect address is not registered in the external provider, or its secret has changed |
| The chat does not answer, and shows *Budget* | [The spend](projects.md#see-the-spend) | The personal budget of that user is exhausted |
| The chat does not show a model | `litellm` | The model does not exist, or the project of the user does not have access |
| `Model is blocked` | `./queve-nano node list` | The [nodes](nodes.md) with that model are paused or away |
| 429 | [Prometheus](https://prometheus.io), and `litellm` | Too many requests for the limit of the key, or for the engine |
| The answers are slow | The engine, and Prometheus | It is full, or does not use the GPU: `nvidia-smi` has to show it |
| The engine restarts | The engine | The model does not fit in the GPU: lower its context, with [`ENGINE_ARGS`](engines.md#options-for-the-size-of-the-gpu) |
| The answers start late when many users ask | `litellm`, and `docker stats` | It uses a whole processor: give it [more processes](operate.md#many-users-at-the-same-time) |
| A batch does not advance | `batches` | It waits for the budget to be renewed, or for the engine to have room |
| A node does not connect | `tunnel`, and [its page](nodes.md#if-it-does-not-connect) | An old password, or a proxy without WebSocket |
| `Another command is changing` a node, or the platform | Your other terminals | Somebody else is changing it, or a command goes on after its terminal was closed: wait until it ends. For a node, [you can cancel it](nodes.md) |
| After an upgrade, it does not start | The one that says `Restarting` | [Go back](operate.md#go-back) to the copy |

## Repair

From less to more. Try again after each step:

1. `docker compose restart <service>`: only that one.
2. `./queve-nano start`: checks `.env`, and creates again what is missing or has changed. It does not touch
   the data.
3. `./queve-nano stop`, and `./queve-nano start`.
4. `./queve-nano restore <copy>`: **loses what was written after the copy**.

## If a coding agent does it

Give it this page. These are the rules that it has to follow:

- **It can read** without asking, with `docker compose ps`, `logs`, `docker inspect --format`, `stats` and
  the requests of the step 4. It starts there, and says what it has found before it changes anything.
- **It does not show secrets.** They are in `.env`, and also in the answers of `docker compose config`,
  `docker compose exec <service> env` and `docker inspect` without `--format`. It loads `.env` with `. ./.env`,
  and does not print it.
- **It asks before** it restarts something, because the answers in progress are cut, and before it changes
  `.env`.
- **It never uses**, without an explicit order, what deletes data: `docker compose down --volumes`,
  `docker volume rm`, `docker system prune --volumes`, `./queve-nano uninstall --delete-data` and
  `./queve-nano restore`.
- It does not edit `compose.yaml`, which each upgrade writes again. The changes go in `.env` or in
  [`compose.override.yaml`](configuration.md).
- The logs have names and emails. It does not send them to other services.

## Ask for help

Open an [issue](https://github.com/queve-ai/queve-nano/issues) with the version (`grep "^version=" queve-nano`),
what you did, the table of the step 1, and the lines of the log around the error. **Remove from them keys, emails
and addresses**: issues are public. For a vulnerability, follow the
[security policy](https://github.com/queve-ai/queve-nano/blob/main/SECURITY.md) instead.
