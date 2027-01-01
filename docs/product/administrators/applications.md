# Applications that spend for users

If your organization has its own web application that uses the models, it can **spend in the name of who has signed in to it**, from the budget that this user already has. Users neither
create nor copy any key, and what they spend there, in the chat and with their keys is in the same account.

It can also **spend its own credits**, that you give to it, with a limit for each user:

| | The credits of each user | [Its own credits](#with-its-own-credits) |
|---|---|---|
| **For** | An application where each one does their own work, such as a notebook | An application that the organization offers and pays for, such as a tutor |
| **Who pays** | Each user, from their projects | The project of the application, which has its owners |
| **What stops an abuse** | The budget of each user | The limit for each user that you write |
| **Are users asked** | Yes, unless it is [trusted](#trusted-or-of-others) | No |

It needs the Web admin edition or the AI services edition, which have the sign-in. There is no application until an administrator registers it. Who writes the application has [their own guide](../developers/user-budgets.md).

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

**It never gives access to a project in which the user is not.** Nor to the ones where they are a consumer without permission to create keys. If you allow only `physics-lab`, who is not in that project cannot spend with the application.

The other options are:

- `--callback`: the path of the application where users return after they sign in. Without it, `/sign-in/callback/`.
- `--offline`: it can go on spending without the user being present, for example in a weekly task. It is off by default.

To change something, run the same command with the new values. What you do not write of the next two sections stays as it was, the secret does not change, and the application asks for its keys again.

```bash
./queve-nano application list
./queve-nano application secret notes
./queve-nano application remove notes
```

- `secret` changes its secret, for example if somebody has seen it. The previous one and the keys of the application stop working at once.
- `remove` also deletes its keys, so it stops spending at once.

## With its own credits

With `--own-project`, in place of `--projects`, the application has a project only for it, with owners:

```bash
./queve-nano application add tutor --url https://tutor.example.org \
  --own-project --owner ana@example.org --each-user 2 --budget 200
```

- `--owner`: who manages it, such as the teacher of the course. Repeat it for more.
- `--each-user`: the credits that each user can spend each week. When they run out, the others go on.
- `--budget`: the credits for all of them together, each week. It is not compulsory, but **write it for safety**: without it, the spend grows with the number of users. `--budget none` removes it.

**From then on, its owners do not need you.** It is [a project as any other](../users/manage-a-project.md), and in *People* they add who can use the application, change how much each one can spend, and see what they have spent.

**Only the people of its project can use the application.** To let others in without adding them, such as everybody in the organization, [write who](#who-can-use-it). Only you can do that.

To change something, run the same command with the new value. What you do not write stays as it was:

```bash
./queve-nano application add tutor --url https://tutor.example.org --own-project --each-user 5
```

- **Only the application spends these credits.** Nobody creates keys in its project, nor uses it in the AI services. Who only uses the application does not see it in their page.
- **Users are not asked for permission**, because the credits are not theirs. But the application receives their name and their email, so it has to tell them.
- The other options of the project, such as its models, are in [LiteLLM](projects-in-litellm.md), with the name of the application.
- If you remove the application, the project stays there, with its people and what was spent. If you register it again with the same name, it goes on with it.

**If the application was registered with an older version**, its users and their limits go on, and its project has no owner. Say who it is:

```bash
./queve-nano project role tutor ana@example.org owner
```

## Who can use it

Without saying anything, everybody who can sign in to the platform can use an application that spends from the projects of each user, and [only the people of its project](#with-its-own-credits), one with its own credits. Write others with `--allow`:

```bash
./queve-nano application add tutor --url https://tutor.example.org --own-project \
  --allow group:teachers --allow ana@example.org
```

| Rule | Who |
|---|---|
| `ana@example.org` | That person |
| `@physics.example.org` | Everybody with an email of that domain |
| `group:teachers` | The members of that group. It can be of the provider of your organization, or created by you in *Groups*, in [Keycloak](projects.md#users) |
| `department=physics` | Those of whom the provider of your organization says it: the name of the claim, and its value |

**One rule is enough.** It is for any application, with its own credits or not.

- To change them, run the command again with all the rules: they replace the previous ones, and the keys of the application end. If you do not write any `--allow`, they stay as they were. `--allow any` is for everybody.
- **Of an application with its own credits, its owners see how many people have come in by a rule, and not who they are.** They do see the ones that they have added.
- Who is not in the rules can sign in, but the application is told that they cannot use it, and receives no key.
- If somebody stops fulfilling them, the application does not receive more keys for them. The one that it already had lasts up to 24 hours.

### What the provider of your organization sends

`group:` and `department=physics` need that your provider sends it in the sign-in. Ask who manages it:

- if it sends the groups, in a claim with the name `groups`. If it has another name, such as `memberOf`, write the rule as `memberOf=teachers`;
- if the groups arrive with their name, or with an identifier. Write in the rule exactly what arrives;
- if they have to be asked for with another *scope*. Then write all of them in `.env`, and run `./queve-nano start`:

```bash
IDP_SCOPES="openid profile email groups"
```

**They are known from the next time that each person signs in**, and also when they change. Who had already signed in may have to sign out and in again.

The platform only keeps what some rule needs. When no application needs it, it is deleted. The applications do not receive it.

> This has been tested with a simulated provider, and not with a real one. Try it first with a person of each kind.

## Trusted, or of others

**The first time that a user signs in to an application, the platform asks them if they accept it.** The page says which application it is, from which projects it is going to spend, and what it is going to know about them. If they do not accept, it cannot do anything:

![The page where a user accepts an application, with what it is going to be able to do](../images/consent.png)

If you change its projects, each user is asked again.

With `--trusted`, the platform does not ask, and users enter directly. It is for the applications of your organization, **when you have checked that they already tell their users that they spend from their budget**. `--no-trusted` goes back.

## From which machine

An application asks for the projects and the keys of its users with its secret. By default, it can only do it **from the internal network of the platform**, on the same machine. If it is on another one, say its address:

```bash
./queve-nano application add notes --url https://notes.example.org --projects personal \
  --from 192.0.2.10
```

| `--from` | From where |
|---|---|
| `192.0.2.10` | That machine. It can be several, or a network such as `192.0.2.0/24`, separated by commas |
| `any` | Anywhere. For an application whose address changes, such as many in the cloud |
| `""` | Only the internal network, as at the beginning |

- **Write its address whenever you can.** Then, a secret that somebody has stolen does not work from another place.
- It is the address that arrives at the platform: if the machine goes out through a router, it is the one of the router, and everything behind it has the same.
- After 10 wrong credentials in 5 minutes, an address has to wait.
- If an application is rejected because of its address, `./queve-nano logs web` says from which one it asked.

**If you have another server in front of the platform**, such as a proxy of your organization, all the requests arrive from it. Write its address in `.env`, and run `./queve-nano start`. The platform then believes what it says about who asks. Write only servers that you control:

```bash
TRUSTED_PROXIES=192.0.2.1
```

## What an application can do

- **Only for who has signed in to it**, with the account of the organization. [Keycloak](https://www.keycloak.org) checks it in each request, and rejects who has been disabled.
- **With the same limits**: the budget of the project, the limit of each person, and the models of the project.
- **It cannot** read the users of the organization, nor see the projects where it is not allowed.

Its keys have its name, in the page of the projects and in [LiteLLM](projects-in-litellm.md), so you can see what is spent with each application.
