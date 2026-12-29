# Develop on your computer

What you need to write your application depends on what it does with its users.

## Do you need this?

**If your application only uses the models, no.** Write it on your computer and call [the API](api.md) of the platform of your organization, with [a key](../users/projects.md#create-a-key). It works from anywhere, and there is nothing to install.

**If [each user spends their own budget](user-budgets.md), the API is not enough**, because now your application also depends on who is using it. You have to see, for example:

- how somebody signs in, and what happens if they do not accept;
- which projects each one can choose, and what they see if they have only one;
- **what your application does when a user has no credits left**, or when somebody is taken out of a project.

To try that you need several users, with projects and budgets that you can change and exhaust. In the platform of your organization they are of real people, and you would have to ask its administrator for each change.

So **install a queve-nano only for you, on your computer**. It comes with example users and projects, and there you are the administrator.

## With which models

There are two ways, and you can use both at once:

| | A small model, on your computer | The models of your organization |
|---|---|---|
| **What it is for** | To write the part of the users: signing in, projects, budgets, errors | To see how your application answers with real models, that run on GPUs |
| **What you need** | Nothing else: it comes with the installation | A key of a project of yours, in the platform of your organization |
| **How it answers** | Simple answers, and slowly without a GPU | As when your application is published |
| **What it costs** | Nothing | It is taken from the project of your key |

In the second one, your queve-nano sends the questions to the platform of your organization with your key. **For that platform everything is yours.** The budgets of the example users only exist on your computer, so you can exhaust the one of `alice` as many times as you want.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 400, "rankSpacing": 55, "nodeSpacing": 30, "padding": 10}}}%%
flowchart LR
    subgraph computer["On your computer"]
        app["<b>Your application</b><br>alice and bob<br>sign in"] --> nano["<b>Your queve-nano</b><br>their projects<br>and budgets"]
    end
    subgraph organization["In your organization"]
        platform["<b>The platform</b><br>its models, on GPUs<br>your project pays"]
    end
    nano -- "your key" --> platform
```

You need Linux, Docker, and some 5 GB of free memory.

## 1. Install it

It is the trial of [First steps](../administrators/first-steps.md), that only listens on your computer. The Web admin edition is enough, because the application is yours:

<!-- x-release-please-start-version -->

```bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | QUEVE_NANO_VERSION=0.10.0 sh -s -- --deployment trial --edition web-admin
cd queve-nano && . ./.env
```

<!-- x-release-please-end -->

The other commands of this page use the variables of `.env`: run them in this same shell.

## 2. Add a model of your organization

You can leave this for later, and start with the small model, `demo-model`.

Write the address of the real platform, your key, and the name of the model there. `my-model` is how it is called on your computer:

```bash
curl http://127.0.0.1:4000/model/new \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H "Content-Type: application/json" -d '{
  "model_name": "my-model",
  "litellm_params": {
    "model": "openai/llm-chat",
    "api_base": "https://ai.example.org/api/openai/v1",
    "api_key": "sk-...",
    "input_cost_per_token": 0.0000002,
    "output_cost_per_token": 0.0000006
  },
  "model_info": {"type": "chat", "supports_function_calling": true}
}'
```

- In `model`, leave `openai/` before the name.
- The two prices are for the example budgets: here, 0.2 and 0.6 credits for a million tokens. [The real ones](api.md#models) are in your platform.
- To add another model, repeat it with other names.

Try it. The first time it can take some seconds to appear:

```bash
curl http://127.0.0.1:8080/api/openai/v1/chat/completions \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H "Content-Type: application/json" \
  -d '{"model": "my-model", "messages": [{"role": "user", "content": "Hello"}]}'
```

## 3. Register your application

If it runs in `http://localhost:3000`:

```bash
./queve-nano application add my-app --url http://localhost:3000 --projects all --from any --trusted
```

It answers with the values that your application needs. `--from any` is safe here, because this platform only listens on your computer. Take out `--trusted` to see the page where each user accepts the application.

Your application goes on as in [Each user spends their own budget](user-budgets.md), with the address `https://127.0.0.1:8443` in place of `https://ai.example.org`. The password of `alice` and `bob` is the one of `echo $DEV_USER_PASSWORD`.

## 4. The certificate

The certificate of your platform is its own, so your application does not trust it. Copy the one that signs it:

```bash
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt platform-ca.crt
```

And tell your application where it is, only while you develop:

| Your application is in | Before starting it |
|---|---|
| Node.js | `export NODE_EXTRA_CA_CERTS=$PWD/platform-ca.crt` |
| Python | `export SSL_CERT_FILE=$PWD/platform-ca.crt REQUESTS_CA_BUNDLE=$PWD/platform-ca.crt` |

In the browser, accept the warning.

## Exhaust a budget

To see what your application does when `alice` has no credits left, lower the budget of one of her projects: open <http://127.0.0.1:4000/ui>, sign in as `admin` with the password of `echo $LITELLM_MASTER_KEY`, and change *Max Budget* in *Teams*. The next request is answered with [a 422, `budget_exceeded`](api.md#errors). Raise it again to go on.

## Go to the real platform

When it works, only its configuration changes:

1. Publish your application in an address that does not change.
2. An administrator [registers it](../administrators/applications.md) in the platform of your organization, and gives you other values. Do not use the ones of your computer.
3. Change the address of the platform and those values.

To try it first with some people, ask the administrator not to mark it as trusted: each one is asked the first time if they accept it.
