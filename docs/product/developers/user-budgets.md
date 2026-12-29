# Each user spends their own budget

If many people use your application, **what each one does in it can be paid from their own budget**, the one that they already have in the platform. Your application does not need a budget for everybody.

For that, the platform has to know who each user is. So they sign in to your application with the account of their organization, and it asks for the models in the name of each one.

It needs the Web admin edition or the AI services edition, which have accounts.

## Why it is better than a key of the application

| | One key for all | Each user, their own budget |
|---|---|---|
| **Who pays** | One project, for everybody. If one user spends it all, it stops for the rest | Each user, from their own projects |
| **Limits** | You have to write them | The ones that each user already has in the platform |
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

## Before you start

To write it and try it, you do not need any of this: [develop on your computer](on-your-computer.md), with example users. This is for when it is going to be used.

**An administrator has to [register your application](../administrators/applications.md).** Tell them:

- its address, such as `https://notes.example.org`;
- in which projects it needs to spend: the personal one of each user, all of them, or some;
- **from which IP address it is going to ask**, if it does not run on the machine of the platform;
- if it has to work when the user is not there.

They give you three values: `issuer`, `client_id` and `client_secret`. The secret is private: with it, and somebody who signs in, your application can spend.

**Unless they trust your application, each user is asked the first time** if they accept that it spends from their budget. If they do not, the sign-in comes back to you with `error=access_denied`. If they trust it, it is you who has to tell your users.

### Where to ask

The examples of this page are for an application on another machine. The address is the one of the platform, `https://ai.example.org`.

If your application runs on the machine of the platform, it can also ask from its internal network. There the addresses are shorter: `http://web:8000/applications/projects`, and `http://litellm:4000/v1` for the models. Join its container to it:

```yaml
services:
  notes:
    networks: [platform]
networks:
  platform:
    name: queve-nano_default
    external: true
```

## Sign in

Use a library of OpenID Connect with the values of the registration: the code flow, with PKCE (`S256`), and the scopes `openid profile email`. The path where users return is `/sign-in/callback/`, unless you asked for another one.

Keep the *access token* of the user: it is the proof that they have signed in to your application. Renew it with the *refresh token* when it expires.

If your application was registered to work without the user, ask for the scope `offline_access` when they turn on something that needs it, and store that token encrypted.

## See their projects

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
      "owner": true,
      "trusted_nodes": false,
      "models": null,
      "limit": 20,
      "limit_remaining": 12.25,
      "limit_reset": "2027-01-04T00:00:00Z"
    }
  ]
}
```

- `id` is for the addresses. **For your data, use `uid`**: it is another one if a project is deleted and created again with the same name.
- `trusted_nodes`: the project has sensitive data, and only uses the [nodes of trust](../administrators/look-after-nodes.md).
- `models`: the names that can be asked for, or `null` if there is no restriction.
- `limit`, `limit_remaining` and `limit_reset`, in credits, are of what is going to be exhausted first: the project, or the user in it. They are `null` without a limit.

## Get a key

| Request | What it does |
|---|---|
| `PUT /api/queve/v1/applications/projects/{id}/key` | Gives a key of the user in that project, in `key`, and when it `expires`: 24 hours later |
| `DELETE /api/queve/v1/applications/projects/{id}/key` | Ends the keys of the user in that project, of this application |

With the key, call the models as in [the API](api.md). Keep it, and ask for another one before it expires, or if the answer is an error 401. The previous one goes on
for 10 minutes, for what is being done.

**The [batches](batches.md) that your application has running go on with the new key.** Ask for it before the previous one expires, also if nobody is using your application: a batch whose key has ended stops. It also stops if you end the keys.

[`GET /api/queve/v1/key`](api.md#budget) says if a key is still valid, what is left, and its project with the same `uid`.

## Know that a project was deleted

If a project is no longer in the list, perhaps the user has only left it. To know if it was deleted, and delete its data, ask without any user:

```bash
curl https://ai.example.org/api/queve/v1/applications/projects/check \
  --user "$CLIENT_ID:$CLIENT_SECRET" -H "Content-Type: application/json" \
  -d '{"uids": ["4f0c1d6be2a94e0b8c1d5a7f3e9b2c60"]}'
```

It answers which ones were deleted, `{"deleted": []}`. It only knows the ones that your application has received.

## Know who is still here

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
      "projects": [{"id": "physics-lab", "uid": "4f0c1d6be2a94e0b8c1d5a7f3e9b2c60"}]
    }
  ]
}
```

- The `id` is the `sub` of their token.
- `active` is `false` if they are disabled, or they do not exist.
- `projects` only has the ones where your application can spend.

## Errors

They have the form `{"error": {"type": "...", "message": "..."}}`:

| Code and type | What happens | What to do |
|---|---|---|
| 401 `invalid_application` | The credential is wrong, the application is not registered, or it cannot ask from that address | Ask the administrator, whose logs say which one it is |
| 429 `too_many_mistakes` | Too many wrong credentials from that address | Check the credential, and wait for the seconds of `Retry-After` |
| 401 `invalid_person` | The token has expired, is of another application, or the user is disabled | Renew it, or ask the user to sign in |
| 404 `project_not_found` | It does not exist, the user is not a member, or it is not allowed | Read the list of projects again |
| 400 `invalid_request` | The question is not written well | |
| 503 `busy` | The platform is busy | Repeat it after the seconds of `Retry-After` |
