# Applications that spend for users

If your organization has its own web application that uses the models, it can **spend in the name of who has signed in to it**, from the budget that this user already has. Users neither
create nor copy any key, and what they spend there, in the chat and with their keys is in the same account.

It needs the Web admin edition or the AI services edition, which have the sign-in. There is no application until an administrator registers it.

## Register it

On the machine of the platform, in the directory of the installation:

```bash
./queve-nano application add notes --url https://notes.example.org --projects personal
```

It answers with the three values that the application needs: `issuer`, `client_id` and `client_secret`. The secret is private: with it, and somebody who signs in, the application can spend.

`--projects` says where it can spend:

| Value | Where |
|---|---|
| `personal` | The personal project of each user |
| `all` | All the projects of each user, also the personal one |
| `physics-lab,chemistry` | Only these projects. It can be only one |
| `personal,physics-lab` | The personal one, and that one |

**It never gives access to a project of which the user is not a member.** If you allow only `physics-lab`, who is not in that project cannot spend with the application.

The other options are:

- `--callback`: the path of the application where users return after they sign in. Without it, `/sign-in/callback/`.
- `--offline`: it can go on spending without the user being present, for example in a weekly task. It is off by default.

To change something, run the same command with the new values: the secret does not change, and the application asks for its keys again.

```bash
./queve-nano application list
./queve-nano application remove notes
```

`remove` also deletes the keys that it had, so it stops spending at once.

## What an application can do

- **Only for who has signed in to it**, with the account of the organization. [Keycloak](https://www.keycloak.org) checks it in each request, and rejects who has been disabled.
- **With the same limits**: the budget of the project, the limit of each member, and the models of the project.
- **It cannot** read the users of the organization, nor see the projects where it is not allowed.

Its keys have its name, in the page of the projects and in [LiteLLM](projects-in-litellm.md), so you can see what is spent with each application.

## For who develops the application

### Sign in

Use OpenID Connect with the values of the registration: the code flow, with PKCE (`S256`), and the scopes `openid profile email`. Keep the *access token* of the user: it is the proof that they have
signed in to your application. Renew it with the *refresh token* when it expires.

If the application was registered with `--offline`, ask for the scope `offline_access` when the user turns on something that works without them, and store that token encrypted.

### Ask

The addresses are only in the internal network of the platform, in `http://web:8000`. Your container has to be in that network:

```yaml
services:
  notes:
    networks: [platform]
networks:
  platform:
    name: queve-nano_default
    external: true
```

Each request has the credential of the application and the token of the user:

```bash
curl http://web:8000/applications/projects \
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
- `trusted_nodes`: the project has sensitive data, and only uses the [nodes of trust](look-after-nodes.md).
- `models`: the names that can be asked for, or `null` if there is no restriction.
- `limit`, `limit_remaining` and `limit_reset`, in credits, are of what is going to be exhausted first: the project, or the user in it. They are `null` without a limit.

### Get a key

| Request | What it does |
|---|---|
| `PUT /applications/projects/{id}/key` | Gives a key of the user in that project, in `key`, and when it `expires`: 24 hours later |
| `DELETE /applications/projects/{id}/key` | Ends the keys of the user in that project, of this application |

With the key, call the models as in [the API](../users/api.md), in `http://litellm:4000/v1` from the internal network. Keep it, and ask for another one before it expires, or if the answer is an error 401. The previous one goes on
for 10 minutes, for what is being done.

**The [batches](../users/api.md#batches) that your application has running go on with the new key.** Ask for it before the previous one expires, also if nobody is using your application: a batch whose key has ended stops. It also stops if you end the keys.

[`GET /api/v1/key`](../users/api.md#what-is-left) says if a key is still valid, what is left, and its project with the same `uid`.

### Know that a project was deleted

If a project is no longer in the list, perhaps the user has only left it. To know if it was deleted, and delete its data, ask without any user:

```bash
curl http://web:8000/applications/projects/check \
  --user "$CLIENT_ID:$CLIENT_SECRET" -H "Content-Type: application/json" \
  -d '{"uids": ["4f0c1d6be2a94e0b8c1d5a7f3e9b2c60"]}'
```

It answers which ones were deleted, `{"deleted": []}`. It only knows the ones that your application has received.

### Know who is still here

Somebody can be disabled, or leave a project, and not sign in to your application again. To take away what you had shared with them, ask for up to 100 users, without their tokens:

```bash
curl http://web:8000/applications/people/check \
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

### Errors

They have the form `{"error": {"type": "...", "message": "..."}}`:

| Code and type | What happens | What to do |
|---|---|---|
| 401 `invalid_application` | The credential is wrong, or the application is not registered | Ask the administrator |
| 401 `invalid_person` | The token has expired, is of another application, or the user is disabled | Renew it, or ask the user to sign in |
| 404 `project_not_found` | It does not exist, the user is not a member, or it is not allowed | Read the list of projects again |
| 400 `invalid_request` | The question is not written well | |
| 503 `busy` | The platform is busy | Repeat it after the seconds of `Retry-After` |
