# Documentation of queve-nano

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../README.md) links to the documentation of the latest release.

| To | In queve-nano | Documentation of the service |
|---|---|---|
| Try the platform | [First steps](getting-started.md) | |
| Install, configure, upgrade and remove it | [Deployment](deployment.md) | [Docker Compose](https://docs.docker.com/compose/) |
| Chat | [The web chat](chat.md) | [LibreChat](https://www.librechat.ai/docs) |
| Manage a project | [Projects, for their owners](projects.md) | |
| Use the API | [Using the API](api.md) | [OpenAI API](https://platform.openai.com/docs/api-reference/chat) |
| Run a model on your machines | [Engines](engines.md) | [vLLM](https://docs.vllm.ai), [SGLang](https://docs.sglang.io), [llama.cpp](https://github.com/ggml-org/llama.cpp) |
| Use the engines of other machines | [Nodes](nodes.md) | [Chisel](https://github.com/jpillora/chisel), [Komodo](https://komo.do/docs/intro) |
| Add, replace and retire models | [Models](models.md) | [LiteLLM](https://docs.litellm.ai/docs/proxy/model_management) |
| Manage keys, budgets and spend | [Administration](deployment.md#administration) | [LiteLLM](https://docs.litellm.ai/docs/proxy/ui) |
| Manage people and roles | [Administration](deployment.md#administration) | [Keycloak](https://www.keycloak.org/docs/latest/server_admin/) |

queve-nano adds as little code of its own as possible. See [what each feature costs, and what you lose
without it](../development/own-code.md#what-each-feature-costs-and-what-you-lose-without-it).

To develop queve-nano, see the [development documentation](../development/README.md).
