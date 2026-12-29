# Development environment

Install the tools of [CONTRIBUTING.md](https://github.com/queve-ai/queve-nano/blob/main/CONTRIBUTING.md#set-up) first.

Generate the secrets, only the first time, and start the development environment:

```bash
uv run nano init --secrets-only
docker compose up --build --wait
```

It has all the [editions](https://github.com/queve-ai/queve-nano/blob/main/AGENTS.md#layout), with the same Compose files as a release, and what is different in
[`compose.dev.yaml`](https://github.com/queve-ai/queve-nano/blob/main/compose.dev.yaml): the image is built, there is a simulated identity provider, and a small model.

It has the gateway (LiteLLM, with PostgreSQL and Redis), a small model on CPU
(llama.cpp), which is downloaded on the first start, the single sign-on (Keycloak)
and the web chat (LibreChat, with FerretDB). Create a key with the
administration API and use the model:

```bash
. ./.env
key=$(curl -s http://127.0.0.1:4000/key/generate -d '{"user_id": "me"}' \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H "Content-Type: application/json" | jq -r .key)
curl http://127.0.0.1:8080/api/openai/v1/chat/completions \
  -H "Authorization: Bearer $key" -H "Content-Type: application/json" \
  -d '{"model": "smollm2-135m-instruct", "messages": [{"role": "user", "content": "Hello"}]}'
```

| Address | What it is | Variable to change the port |
|---|---|---|
| <https://127.0.0.1:8443> | The platform, as people see it: the chat and the API | `HTTPS_PORT` |
| <http://127.0.0.1:8080/api/openai/v1> | Only the API, without TLS | `HTTP_PORT` |
| <http://127.0.0.1:4000/ui> | Administration of LiteLLM (user `admin`, password `LITELLM_MASTER_KEY`) | `LITELLM_PORT` |
| <http://127.0.0.1:9090> | Prometheus, without a password | `PROMETHEUS_PORT` |
| <http://127.0.0.1:8081/auth/admin> | Administration of Keycloak (user `admin`, password `KEYCLOAK_ADMIN_PASSWORD`) | `KEYCLOAK_PORT` |
| <http://127.0.0.1:9120> | Komodo, for the managed nodes (user `admin`, password `KOMODO_ADMIN_PASSWORD`) | `KOMODO_PORT` |

The realm `organization` of Keycloak plays the part of the external identity
provider. It has two people, `alice` and `bob`, with the password
`DEV_USER_PASSWORD`. The realms and the databases are only created on the first
start: after changing their files, start again with `docker compose down --volumes`.

The browser warns about the certificate of the first address, because Caddy issues it
itself. The addresses only listen on `127.0.0.1`. On a remote machine, use an SSH tunnel.

## The recipes of the engines

Each engine is a Compose file, that the platform, the managed nodes and whoever starts it by hand share. The
[guide of the engines](../product/administrators/engines.md) explains how they are used:

| Engine | Recipe |
|---|---|
| vLLM | [`engines/vllm/compose.yaml`](https://github.com/queve-ai/queve-nano/blob/main/editions/models-api/engines/vllm/compose.yaml) |
| SGLang | [`engines/sglang/compose.yaml`](https://github.com/queve-ai/queve-nano/blob/main/editions/models-api/engines/sglang/compose.yaml) |
| vLLM-Omni | [`engines/vllm-omni/compose.yaml`](https://github.com/queve-ai/queve-nano/blob/main/editions/models-api/engines/vllm-omni/compose.yaml) |
| stable-diffusion.cpp, `sd-cpp` | [`engines/sd-cpp/compose.yaml`](https://github.com/queve-ai/queve-nano/blob/main/editions/models-api/engines/sd-cpp/compose.yaml) |
| audio.cpp, `audio-cpp` | [`engines/audio-cpp/compose.yaml`](https://github.com/queve-ai/queve-nano/blob/main/editions/models-api/engines/audio-cpp/compose.yaml) |
| llama.cpp | [`engines/llama-cpp/compose.yaml`](https://github.com/queve-ai/queve-nano/blob/main/editions/models-api/engines/llama-cpp/compose.yaml) |
