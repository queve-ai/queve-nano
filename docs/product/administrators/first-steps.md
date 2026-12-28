# First steps

A trial on your computer, from nothing, with a part for each [edition](editions.md). It only listens on your machine, and has
example users and projects.

Here you try both roles: the **administrator**, who installs the platform and manages it, and the **user**, who uses its models. Each
part says which one it is.

## 1. Install it

1. Install the trial, in the directory `queve-nano`. It is the AI Services Edition, that has everything. It needs about 5 GB of
    free memory, and the first time takes several minutes:

    <!-- x-release-please-start-version -->

    ```bash
    curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | QUEVE_NANO_VERSION=0.8.0 sh -s -- --deployment trial
    ```

    <!-- x-release-please-end -->

    To try a smaller one, add `--edition web-admin` or `--edition models-api`. You can go to a larger one later, but the example
    projects are only created here, when installing.

2. Enter in that directory, and load in the shell the variables of `.env`, such as the passwords and the example key:

    ```bash
    cd queve-nano && . ./.env
    ```

    The commands of this page use them, so run all of them in this same shell. In another one, load them again.

## 2. The API

The trial has an example project with a key, `DEMO_KEY`, and a small model, `demo-model`, whose answers are
simple:

```bash
curl http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer $DEMO_KEY" -H "Content-Type: application/json" \
  -d '{"model": "demo-model", "messages": [{"role": "user", "content": "Hello"}]}'
```

It answers in a single line. This is the main part of it, with more space:

```json
{
  "model": "demo-model",
  "choices": [
    {
      "finish_reason": "stop",
      "message": {
        "role": "assistant",
        "content": "Hello. How can I assist you today?"
      }
    }
  ],
  "usage": { "prompt_tokens": 31, "completion_tokens": 10, "total_tokens": 41 }
}
```

This is what a **user** does from a program. The user can also ask how much is left to the key:

```bash
curl http://127.0.0.1:8080/api/v1/key -H "Authorization: Bearer $DEMO_KEY"
```

The key has a budget of 20 credits, that is renewed each week. Such a short question costs almost nothing:

```json
{
  "data": {
    "label": "demo",
    "usage": 0.0,
    "limit": 20.0,
    "limit_remaining": 20.0,
    "limit_reset": "2027-01-04T00:00:00Z"
  }
}
```

The **administrator** manages all this in LiteLLM. Open <http://127.0.0.1:4000/ui>, and sign in as `admin`, with the password that
`echo $LITELLM_MASTER_KEY` shows. *Demo project* is in *Teams*, and there the administrator
[creates other projects and keys](projects-in-litellm.md), and [adds models](models.md#add-a-model).

![The example project in LiteLLM, with what it has spent and its budget](../images/litellm-demo.png)

## 3. The page of the projects

**In the Web Admin Edition and the AI Services Edition.** This is what each **user** does, without
asking an administrator.

1. Open <https://127.0.0.1:8443/portal>, and accept the warning about the certificate, that is of the trial itself.
2. Sign in as `alice`, with the password that `echo $DEV_USER_PASSWORD` shows.
3. She has a personal project and two shared ones. She owns *Physics lab*, where `bob` is a member with a limit. In *Library
   assistant* it is the other way round.
4. [Create a key](../users/projects.md#create-a-key) in one of them, and use it as the one of the example. As owner of *Physics
   lab*, [change the limit](../users/manage-a-project.md) of `bob`.

![The page of the projects of alice: the personal one, one where she is a member, and one that she owns](../images/projects.png)

There is more in the guide of the users, [Projects and keys](../users/projects.md), and in the one of the administrators,
[Users, projects and spend](projects.md).

## 4. The chat

**In the AI Services Edition.** This is what each **user** does.

1. Open <https://127.0.0.1:8443>, and sign in as `alice` or `bob`, with the same password.
2. Choose `llm-chat`, and write. It is another name of the same model, that an administrator can point to a better one without users
   noticing: see [Models](models.md#replace-and-retire-a-model).
3. Go back to `/portal`: what the chat has spent is in the personal project.

![The web chat, with a question and its answer](../images/chat.png)

There is more in the guide of the users, [The web chat](../users/chat.md).

## 5. The monitoring

The dashboards are for the **administrator**. Open <https://127.0.0.1:8443/grafana>, and sign in as `admin`:

- In the Web Admin Edition and the AI Services Edition, with the same password as `alice` and `bob`.
- In the Models API Edition, with the password that `echo $GRAFANA_ADMIN_PASSWORD` shows.

Users such as `alice` cannot enter, unless an administrator [gives them a role](dashboards.md#who-sees-them) to do it.

![The dashboard of the platform, with the requests, the tokens and the time of each answer](../images/dashboards.png)

There is more in the guide of the administrators, [Dashboards](dashboards.md).

## And then

- Change what you have, in `.env`: [Configuration](configuration.md).
- Remove the trial with everything that it has: `./queve-nano uninstall --delete-data`.
- [Install it for real use](install.md#install-for-production), in another directory: a trial cannot become one.
