# Applications that spend for users

If your organization has its own web application that uses the models, it can **spend in the name of who has signed in to it**, from the budget that this user already has. Users neither
create nor copy any key, and what they spend there, in the chat and with their keys is in the same account.

It needs the Web admin edition or the AI services edition, which have the sign-in. There is no application until an administrator registers it. Who writes the application has [their own guide](../developers/sign-in.md).

## Register it

On the machine of the platform, in the directory of the installation:

```bash
./queve-nano application add notes --url https://notes.example.org --projects personal
```

It answers with the three values that its developer needs: `issuer`, `client_id` and `client_secret`. The secret is private: with it, and somebody who signs in, the application can spend.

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
