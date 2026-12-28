# First steps

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

These steps are for a whole [trial](install.md#install-a-trial), which has all the [layers](install.md#choose-the-layers).
Without the web (`--web no`), start with step 3, and use the name of the model, `granite-4.0-350m`, because `llm-chat` comes with
the chat.

1. **Chat.** Open <https://127.0.0.1:8443> and accept the warning about the certificate.
   Sign in as `alice` or `bob`, with the `DEV_USER_PASSWORD` that is in `.env`. The model is
   small, so its answers are simple.
2. **Projects.** Open <https://127.0.0.1:8443/portal>. `alice` owns *Physics lab*, where `bob`
   is a member with a limit, and the other way round in *Library assistant*. Create a key, or
   [manage the members](../users/manage-a-project.md).
3. **Administration.** Open <http://127.0.0.1:4000/ui> and sign in as `admin`, with the
   `LITELLM_MASTER_KEY` that is in `.env`. Add your models in *Models*, and see
   the spend in *Usage*.
4. **API.** Use one of the keys:

   ```bash
   curl http://127.0.0.1:8080/v1/chat/completions \
     -H "Authorization: Bearer sk-..." -H "Content-Type: application/json" \
     -d '{"model": "llm-chat", "messages": [{"role": "user", "content": "Hello"}]}'
   ```
