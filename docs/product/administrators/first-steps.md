# First steps

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

A trial on your computer, from nothing, with a part for each [edition](editions.md). It only listens on your machine, and has
example people and projects.

## 1. Install it

1. Install the trial, in the directory `queve-nano`. It is the edition *AI services*, **with all the modules**. It needs about 4 GB of
   free memory, and the first time takes several minutes:

   <!-- x-release-please-start-version -->

   ```bash
   curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | QUEVE_NANO_VERSION=0.8.0 sh -s -- --deployment trial
   ```

   <!-- x-release-please-end -->

   To try a smaller one, add `--edition web-admin` or `--edition models-api`. Then skip the steps that say another edition. You can
   go to a larger one later, but the example projects are only created here, when installing.
2. See the passwords that it has generated, which you need below:

   ```bash
   cd queve-nano
   grep -E '^(DEV_USER_PASSWORD|LITELLM_MASTER_KEY|MODEL_NAME)=' .env
   ```

## 2. The API

**With any edition.** This is what an administrator does.

1. Open <http://127.0.0.1:4000/ui>, the administration of LiteLLM. Sign in as `admin`, with the `LITELLM_MASTER_KEY`.
2. In *Models* there is a small one, with the name of `MODEL_NAME`. Its answers are simple. You can add yours.
3. In *Virtual Keys*, create a key with a budget, and copy it.
4. Use it, with the `MODEL_NAME`:

   ```bash
   curl http://127.0.0.1:8080/v1/chat/completions \
     -H "Authorization: Bearer sk-..." -H "Content-Type: application/json" \
     -d '{"model": "granite-4.0-350m", "messages": [{"role": "user", "content": "Hello"}]}'
   ```

5. Ask how much is left to it:

   ```bash
   curl http://127.0.0.1:8080/api/v1/key -H "Authorization: Bearer sk-..."
   ```

With *Models API*, you have finished: there is no page for people, and <https://127.0.0.1:8443> answers 404.

## 3. The page of the projects

**From *Web admin*.** This is what each person does, without asking you.

1. Open <https://127.0.0.1:8443/portal>, and accept the warning about the certificate, that is of the trial itself.
2. Sign in as `alice`, with the `DEV_USER_PASSWORD`.
3. She has a personal project and two shared ones. She owns *Physics lab*, where `bob` is a member with a limit. In *Library
   assistant* it is the other way round.
4. [Create a key](../users/projects.md#create-a-key) in one of them, and use it as in the previous step. As owner of *Physics
   lab*, [change the limit](../users/manage-a-project.md) of `bob`.

## 4. The chat

**With *AI services*, and the module of the chat.**

1. Open <https://127.0.0.1:8443>, and sign in as `alice` or `bob`, with the same password.
2. Choose `llm-chat`, and write. It is another name of the same model, that you can point to a better one without anybody
   noticing: see [Models](models.md#replace-and-retire-a-model).
3. Go back to `/portal`: what the chat has spent is in the personal project.

## 5. The monitoring

**With any edition, and its module.** Open <https://127.0.0.1:8443/grafana>. From *Web admin*, the person needs
[a role](dashboards.md#who-sees-them). With *Models API*, sign in as `admin`, with the `GRAFANA_ADMIN_PASSWORD` of `.env`.

## And then

- Change what you have, in `.env`: [Change the edition or the modules](editions.md#change-the-edition-or-the-modules).
- Remove the trial with everything that it has: `./queve-nano uninstall --delete-data`.
- [Install it for real use](install.md#install-for-production), in another directory: a trial cannot become one.
