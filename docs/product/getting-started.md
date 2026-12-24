# First steps

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../README.md) links to the documentation of the latest release.

These steps are for a trial, installed with `./queve-nano install` [as the deployment guide says](deployment.md#install).

1. **Chat.** Open <https://127.0.0.1:8443> and accept the warning about the certificate.
   Sign in as `alice` or `bob`, with the `DEV_USER_PASSWORD` that is in `.env`. The
   answers of the test model are poor: it is only there to try the platform.
2. **Administration.** Open <http://127.0.0.1:4000/ui> and sign in as `admin`, with the
   `LITELLM_MASTER_KEY` that is in `.env`. Add your models in *Models* and create keys,
   with their budgets, in *Virtual Keys*.
3. **API.** Use one of those keys:

   ```bash
   curl http://127.0.0.1:8080/v1/chat/completions \
     -H "Authorization: Bearer sk-..." -H "Content-Type: application/json" \
     -d '{"model": "llm-chat", "messages": [{"role": "user", "content": "Hello"}]}'
   ```
