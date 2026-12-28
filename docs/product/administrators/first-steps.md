# First steps

A trial on your computer, from nothing, with a part for each [edition](editions.md). It only listens on your machine, and has
example people and projects.

## 1. Install it

1. Install the trial, in the directory `queve-nano`. It is the edition *AI services*, that has everything. It needs about 5 GB of
   free memory, and the first time takes several minutes:

   <!-- x-release-please-start-version -->

   ```bash
   curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | QUEVE_NANO_VERSION=0.8.0 sh -s -- --deployment trial
   ```

   <!-- x-release-please-end -->

   To try a smaller edition, add `--edition web-admin` or `--edition models-api` at the end of the command. This page has a part
   for each thing that you can try, and not all the editions have all of them:

   | Part | Models API | Web admin | AI services |
   |---|---|---|---|
   | [The API](#2-the-api) | Yes | Yes | Yes |
   | [The page of the projects](#3-the-page-of-the-projects) | No | Yes | Yes |
   | [The chat](#4-the-chat) | No | No | Yes |
   | [The monitoring](#5-the-monitoring) | Yes | Yes | Yes |

2. Enter in that directory, and read its passwords and its key, which you need below:

   ```bash
   cd queve-nano && . ./.env
   ```

## 2. The API

**With any edition.** The trial has an example project with a key, `DEMO_KEY`, and a small model, `demo-model`, whose answers are
simple:

```bash
curl http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer $DEMO_KEY" -H "Content-Type: application/json" \
  -d '{"model": "demo-model", "messages": [{"role": "user", "content": "Hello"}]}'
```

Ask how much is left to the key:

```bash
curl http://127.0.0.1:8080/api/v1/key -H "Authorization: Bearer $DEMO_KEY"
```

To see it as an administrator, open <http://127.0.0.1:4000/ui>, and sign in as `admin`, with the password that
`echo $LITELLM_MASTER_KEY` shows. *Demo project* is in *Teams*, and there you can
[create other projects and keys](projects-in-litellm.md), or [add your models](models.md#add-a-model).

![The example project in LiteLLM, with what it has spent and its budget](../images/litellm-demo.png)

With *Models API* there is no page for users, and <https://127.0.0.1:8443> answers 404: go on with [the monitoring](#5-the-monitoring).

## 3. The page of the projects

**From *Web admin*.** This is what each person does, without asking you.

1. Open <https://127.0.0.1:8443/portal>, and accept the warning about the certificate, that is of the trial itself.
2. Sign in as `alice`, with the password that `echo $DEV_USER_PASSWORD` shows.
3. She has a personal project and two shared ones. She owns *Physics lab*, where `bob` is a member with a limit. In *Library
   assistant* it is the other way round.
4. [Create a key](../users/projects.md#create-a-key) in one of them, and use it as the one of the example. As owner of *Physics
   lab*, [change the limit](../users/manage-a-project.md) of `bob`.

![The page of the projects of alice: the personal one, one where she is a member, and one that she owns](../images/projects.png)

[Projects and keys](../users/projects.md) is the guide for the users, and [Users, projects and spend](projects.md), for you.

## 4. The chat

**With *AI services*.**

1. Open <https://127.0.0.1:8443>, and sign in as `alice` or `bob`, with the same password.
2. Choose `llm-chat`, and write. It is another name of the same model, that you can point to a better one without anybody
   noticing: see [Models](models.md#replace-and-retire-a-model).
3. Go back to `/portal`: what the chat has spent is in the personal project.

![The web chat, with a question and its answer](../images/chat.png)

[The web chat](../users/chat.md) is the guide for the users.

## 5. The monitoring

**With any edition.** Open <https://127.0.0.1:8443/grafana>. From *Web admin*, the person needs
[a role](dashboards.md#who-sees-them). With *Models API*, sign in as `admin`, with the password that `echo $GRAFANA_ADMIN_PASSWORD` shows.

![The dashboard of the platform, with the requests, the tokens and the time of each answer](../images/dashboards.png)

[Dashboards](dashboards.md) explains each part.

## And then

- Change what you have, in `.env`: [Configuration](configuration.md).
- Remove the trial with everything that it has: `./queve-nano uninstall --delete-data`.
- [Install it for real use](install.md#install-for-production), in another directory: a trial cannot become one.
