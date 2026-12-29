# Projects and keys in LiteLLM

In the [Models API Edition](install.md#models-api-edition), administrators manage everything in the web page of [LiteLLM](https://www.litellm.ai). Users have
neither accounts nor pages: they only receive a key.

With *Web admin* or *AI services*, users create their own keys in the page of queve-nano: see
[Users, projects and spend](projects.md).

## Enter

Open <http://127.0.0.1:4000/ui>, and sign in as `admin`, with the `LITELLM_MASTER_KEY` of `.env`. It only listens on the
machine itself: from your computer, open a tunnel first, and then the same address:

```bash
ssh -L 4000:127.0.0.1:4000 you@ai.example.org
```

LiteLLM has many more sections than the ones that you need: *Teams*, *Virtual Keys*, *Usage* and, for the
[models](models.md), *Model Management*.

If you are several administrators, create in *Internal Users* one for each, with the role *Proxy Admin* and a password.

## Create a project

**A project is a team of LiteLLM.** Its own *Projects* are another thing, and are not used here. In *Teams* you see all of them, with
what they have spent and their budget:

![The teams of LiteLLM, with the spend and the budget of each one](../images/litellm-teams.png)

Press **Create Team**, and write:

![The form of a new team, with its name, its models, its budget and when it is renewed](../images/litellm-team-new.png)

1. **Team Name**: the one of the project.
2. **Models**: the ones that it can use.
3. **Max Budget**: what all its keys can spend together. LiteLLM writes dollars, and they are the
   [credits](models.md#add-a-model) in which you write the prices.
4. **Reset Budget**: how often it starts again, such as *weekly*. Without it, the budget is for ever.

Leave the rest as it is. In particular, **Lens** and **Store prompts in spend logs** would keep what users ask.

## Create a key

Create one for each user or program, to know what each one spends and to be able to block only that one. In *Virtual Keys*, press
**Create New Key**:

![The form of a new key, of a service account of a team](../images/litellm-key-new.png)

1. **Owned By**: *Service Account*. The key is then of the project, and not yours.
2. **Team**: the one of its project, that pays for what the key spends.
3. **Service Account ID**: a name to recognise it, such as the user and what it is for.
4. In **Optional Settings** you can give it a budget of its own, inside the one of the project.

**LiteLLM only shows the key once.** Copy it, and send it to the user by a private way, with the address of the platform, such as
`https://ai.example.org/v1`. The address that LiteLLM shows next to it is only for the machine itself.

The user has [the API](../developers/api.md), and can ask [what is left](../developers/api.md#what-is-left).

## Limit what a key spends in some hours

A program with a mistake can spend the budget of the week in one night. To avoid it, give its key another limit, for a shorter time. Both are applied, and the first one that is exhausted
stops the key.

In the form of the key, open **Optional Settings**, **Advanced Budget Settings**, and press **Add Budget Window**. Choose how often it is renewed, and how many credits it has:

![A budget of 5 credits a day, in the form of a key](../images/litellm-key-windows.png)

The page has *Hourly*, *Daily*, *Weekly* and *Monthly*. For another time, such as 5 hours, or for a key that a user has created in the page of queve-nano, use the API, on the machine of the
platform, in the directory of the installation:

```bash
. ./.env
curl http://127.0.0.1:4000/key/update -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{"key": "sk-...", "budget_limits": [{"budget_duration": "5h", "max_budget": 5}]}'
```

It replaces the limits of this kind that the key had. An empty list, `[]`, removes them.

- When it is exhausted, the requests receive an error that says which limit it is, such as `Key over 5h budget`.
- After the hour when it is renewed, LiteLLM can take up to some 10 minutes to accept requests again.
- [What is left](../developers/api.md#what-is-left) of a key does not count this limit, only the others.

## Block or delete a key

Do it when a user leaves: in this edition nobody does it for you. In *Virtual Keys*, open the key. The menu of the three dots
has **Block key**, that you can undo, and **Delete key**:

![A key, with what it can still spend, and the menu to block or delete it](../images/litellm-key.png)

## See the spend

*Usage* shows it by day and by model. At the top, choose *Team Usage* to see it by project; the tab *Key Activity* has each
key. It has neither the questions nor the answers.

![The spend of the teams, by day and by model](../images/litellm-usage.png)
