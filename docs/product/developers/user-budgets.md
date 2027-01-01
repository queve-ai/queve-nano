# Each user spends their own budget

If several people use your application with one key, they all spend from the same credits. **One of them can use them all**, by mistake or not, and then it stops for everybody.

To avoid it, let each user spend **from their own budget**, the one that they already have in the platform. Then nobody can spend what is of the others, each one sees and controls what they use, and you do not have to write any limit. If they choose a shared project, its owner can [limit what each member spends](../users/manage-a-project.md).

For that, the platform has to know who each user is. So they sign in to your application with the account of their organization, and it asks for the models in the name of each one.

**If it is your organization who pays for the application**, ask the administrator to give it [its own credits](../administrators/applications.md#with-its-own-credits), with a limit for each user. You write the same: users sign in, and in [the list of projects](#see-their-projects) there is only one, the one of the application. They are not asked for permission, so tell them that you receive their name and their email.

It needs the Web admin edition or the AI services edition, which have accounts.

## Why it is better than a key of the application

| | One key for all | Each user, their own budget |
|---|---|---|
| **If somebody abuses** | They can use all the credits, and it stops for everybody | They only use up their own, and the others do not notice it |
| **Limits for each user** | You have to write them | The ones that each user already has in the platform |
| **What each one has spent** | Only you can know it, if you write it down | Each user sees it in the platform |
| **Who pays** | One project, for everybody | Each user, from their own projects |
| **Projects** | You do not know them | You receive the ones of the user, for example to share work with their members |
| **Accounts and passwords** | You have to manage them | You do not have any: the platform signs them in |
| **When somebody leaves** | You have to find out | They can no longer sign in, and [you can ask](#know-who-is-still-here) |

If your application has no users, such as a script or a task at night, [a key](api.md) is what you need.

## How it works

1. A user opens your application, and signs in with the account of their organization in the page of the platform.
2. Your application receives a *token*, the proof that this user has signed in to it.
3. With it, it asks the platform for the projects of the user, and for a key in the one that is going to pay.
4. It uses the models with that key, as in [the API](api.md), and **what they cost is taken from the budget of that user in that project**.

The key lasts a day, and only your application has it: users neither create nor copy any.

This page goes in the order in which you will do it: [write your application](#write-your-application), [try it on your computer, with example users](#try-it-with-example-users), and [publish it](#publish-your-application).

## Write your application

Your application asks these things to the platform. In the examples its address is `https://ai.example.org`.

### Sign in

Use a library of OpenID Connect with the values of the registration: the code flow, with PKCE (`S256`), and the scopes `openid profile email`. The path where users return is `/sign-in/callback/`, unless you asked for another one.

Keep the *access token* of the user: it is the proof that they have signed in to your application. Renew it with the *refresh token* when it expires.

If your application was registered to work without the user, ask for the scope `offline_access` when they turn on something that needs it, and store that token encrypted.

### See their projects

Each request has the credential of the application and the token of the user:

```bash
curl https://ai.example.org/api/queve/v1/applications/projects \
  --user "$CLIENT_ID:$CLIENT_SECRET" -H "X-Person-Token: $ACCESS_TOKEN"
```

```json
{
  "projects": [
    {
      "id": "physics-lab",
      "uid": "4f0c1d6be2a94e0b8c1d5a7f3e9b2c60",
      "name": "Physics lab",
      "personal": false,
      "role": "owner",
      "owner": true,
      "trusted_nodes": false,
      "models": null,
      "limit": 20,
      "limit_remaining": 12.25,
      "limit_reset": "2027-01-04T00:00:00Z",
      "limit_of": "project",
      "person_limit": null
    }
  ]
}
```

- `id` is for the addresses. **For your data, use `uid`**: it is another one if a project is deleted and created again with the same name.
- `role` is what the user can do in the project: `owner`, `editor` or `consumer`. In the project of your application, who uses it is usually a `consumer`, and its owners manage it. `owner` says the same as before the roles, and will not be there from 0.13 on.
- `trusted_nodes`: the project has sensitive data, and only uses the [nodes of trust](../administrators/look-after-nodes.md).
- `models`: the names that can be asked for, or `null` if there is no restriction.
- `limit`, `limit_remaining` and `limit_reset`, in credits, are of what is going to be exhausted first: the project, or the user in it. They are `null` without a limit. `limit_of` says which one: `project` or `person`.
- `person_limit` has the same three of the user in the project, also when the project is exhausted before, or `null` if they have no limit there. **Show this one to the user**: the one of the project is of everybody.

### Get a key

| Request | What it does |
|---|---|
| `PUT /api/queve/v1/applications/projects/{id}/key` | Gives a key of the user in that project, in `key`, and when it `expires`: 24 hours later |
| `DELETE /api/queve/v1/applications/projects/{id}/key` | Ends the keys of the user in that project, of this application |

With the key, call the models as in [the API](api.md). Keep it, and ask for another one before it expires, or if the answer is an error 401. The previous one goes on
for 10 minutes, for what is being done.

**The [batches](batches.md) that your application has running go on with the new key.** Ask for it before the previous one expires, also if nobody is using your application: a batch whose key has ended stops. It also stops if you end the keys.

### Show what is left, and what each model costs

Your application spends what is of the user, so perhaps you want to show them how much they have left. With the key that you have just received:

```bash
curl https://ai.example.org/api/queve/v1/key -H "Authorization: Bearer $KEY"
```

It has much more, but this is what you need:

```json
{
  "data": {
    "limit": 20,
    "limit_remaining": 12.25,
    "limit_reset": "2027-01-04T00:00:00Z",
    "project": {"id": "physics-lab", "name": "Physics lab"}
  }
}
```

| To show | Use |
|---|---|
| **What is left**: *12.25 of 20 credits, until January 4* | `limit_remaining`, `limit` and `limit_reset`. If they are `null`, there is no limit |
| **What is left in each project**, so that the user chooses one | The same fields in [the list of projects](#see-their-projects), without asking for any key |
| **What a model costs**, before using it | `pricing`, in [`GET /api/queve/v1/models`](api.md#models), with the same key |

- **Ask again after each answer**, and not all the time: the spend takes some seconds to appear.
- In a shared project, the others also spend. So what is left can go down without this user doing anything.
- When there is nothing left, the models answer with [a 422, `budget_exceeded`](api.md#errors). Say when it is renewed, with `limit_reset`.

The same answer says if a key is still valid. All its fields are in [the API](api.md#budget).

### Know that a project was deleted

If a project is no longer in the list, perhaps the user has only left it. To know if it was deleted, and delete its data, ask without any user:

```bash
curl https://ai.example.org/api/queve/v1/applications/projects/check \
  --user "$CLIENT_ID:$CLIENT_SECRET" -H "Content-Type: application/json" \
  -d '{"uids": ["4f0c1d6be2a94e0b8c1d5a7f3e9b2c60"]}'
```

It answers which ones were deleted, `{"deleted": []}`. It only knows the ones that your application has received.

### Know who is still here

Somebody can be disabled, or leave a project, and not sign in to your application again. To take away what you had shared with them, ask for up to 100 users, without their tokens:

```bash
curl https://ai.example.org/api/queve/v1/applications/people/check \
  --user "$CLIENT_ID:$CLIENT_SECRET" -H "Content-Type: application/json" \
  -d '{"ids": ["7d3c1a52-0d7e-4a53-9a55-0c0b7d2f6a11"]}'
```

```json
{
  "people": [
    {
      "id": "7d3c1a52-0d7e-4a53-9a55-0c0b7d2f6a11",
      "active": true,
      "allowed": true,
      "projects": [{"id": "physics-lab", "uid": "4f0c1d6be2a94e0b8c1d5a7f3e9b2c60"}]
    }
  ]
}
```

- The `id` is the `sub` of their token.
- `active` is `false` if they are disabled, or they do not exist.
- `allowed` is `false` if the administrator has chosen who can use your application, and they no longer can.
- `projects` only has the ones where your application can spend.

### Errors

They have the form `{"error": {"type": "...", "message": "..."}}`:

| Code and type | What happens | What to do |
|---|---|---|
| 401 `invalid_application` | The credential is wrong, the application is not registered, or it cannot ask from that address | Ask the administrator, whose logs say which one it is |
| 429 `too_many_mistakes` | Too many wrong credentials from that address | Check the credential, and wait for the seconds of `Retry-After` |
| 401 `invalid_person` | The token has expired, is of another application, or the user is disabled | Renew it, or ask the user to sign in |
| 403 `not_allowed` | The administrator has [chosen who can use](../administrators/applications.md#who-can-use-it) your application, and this user cannot | Tell the user, and do not ask again until they sign in another time |
| 404 `project_not_found` | It does not exist, the user is not in it, or it is not allowed | Read the list of projects again |
| 400 `invalid_request` | The question is not written well | |
| 503 `busy` | The platform is busy | Repeat it after the seconds of `Retry-After` |

## Try it with example users

What your application does depends now on who is using it: which projects each one can choose, what they see without credits, or what happens if they do not accept. To try that you need several users, with budgets that you can change and exhaust. In the
platform of your organization they are of real people, and you would have to ask its administrator for each change.

So **install a queve-nano only for you, on your computer**. It comes with example users, `alice` and `bob`, with their projects, and there you are the administrator.

### With which models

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

### 1. Install it

It is the trial of [First steps](../administrators/first-steps.md), that only listens on your computer. The Web admin edition is enough, because the application is yours:

<!-- x-release-please-start-version -->

```bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | QUEVE_NANO_VERSION=0.12.0 sh -s -- --deployment trial --edition web-admin
cd queve-nano && . ./.env
```

<!-- x-release-please-end -->

The other commands of this part use the variables of `.env`: run them in this same shell.

### 2. Add a model of your organization

You can leave this for later, and start with the small model, `demo-model`.

Connect your queve-nano to the real platform. It asks for your key, and adds the models that the key can use, with their real prices:

```bash
./queve-nano connect https://ai.example.org --prefix org-
```

`org-` goes before their names, so that you know which ones are not on your computer: `llm-chat` is here `org-llm-chat`. The command says which ones it has added, and `./queve-nano connect status` what is left to your key. [More about it](../administrators/models.md#use-the-models-of-another-platform).

Try it. The first time it can take some seconds to appear:

```bash
curl http://127.0.0.1:8080/api/openai/v1/chat/completions \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H "Content-Type: application/json" \
  -d '{"model": "org-llm-chat", "messages": [{"role": "user", "content": "Hello"}]}'
```

### 3. Register your application

If it runs in `http://localhost:3000`:

```bash
./queve-nano application add my-app --url http://localhost:3000 --projects all --from any --trusted
```

It answers with the values that your application needs. `--from any` is safe here, because this platform only listens on your computer.

Give them to your application, with the address `https://127.0.0.1:8443` in place of `https://ai.example.org`. The password of `alice` and `bob` is the one of `echo $DEV_USER_PASSWORD`.

### 4. The certificate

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

### 5. Try what happens to each user

Sign in as `alice`, and as `bob` in a private window, and look at what your application does in each case:

| To see | Do this |
|---|---|
| **A user has no credits left** | Lower the budget of one of their projects. The next request is answered with [a 422, `budget_exceeded`](api.md#errors) |
| **A user leaves a project** | Take them out of it, as its owner, in the page of the project: `https://127.0.0.1:8443/portal` |
| **A user does not accept** | Run `./queve-nano application add my-app --url http://localhost:3000 --projects all --no-trusted`, and press *Do not accept* in the page that asks for it |

To lower a budget, open <http://127.0.0.1:4000/ui>, sign in as `admin` with the password of `echo $LITELLM_MASTER_KEY`, and change *Max Budget* in *Teams*. Raise it again to go on.

## Publish your application

When it works, only its configuration changes. **An administrator has to [register it](../administrators/applications.md) in the platform of your organization.** Tell them:

- its address, that cannot change, such as `https://notes.example.org`;
- in which projects it needs to spend: the personal one of each user, all of them, or some;
- **from which IP address it is going to ask**, if it does not run on the machine of the platform;
- if it has to work when the user is not there;
- if it is only for some people.

They give you three values, `issuer`, `client_id` and `client_secret`, that take the place of the ones of your computer. Change also the address of the platform. The secret is private: with it, and somebody who signs in, your application can spend.

**Unless they trust your application, each user is asked the first time** if they accept that it spends from their budget. If they do not, the sign-in comes back to you with `error=access_denied`. If they trust it, it is you who has to tell your users.

To try it first with some people, ask the administrator not to mark it as trusted: then each one is asked.

### On the machine of the platform

If your application runs there, it can also ask from the internal network of the platform. There the addresses are shorter: `http://web:8000/applications/projects`, and `http://litellm:4000/v1` for the models. Join its container to it:

```yaml
services:
  notes:
    networks: [platform]
networks:
  platform:
    name: queve-nano_default
    external: true
```
