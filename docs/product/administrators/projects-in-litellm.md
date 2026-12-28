# Projects and keys in LiteLLM

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](https://github.com/queve-ai/queve-nano#documentation) links to the documentation of the
> latest release.

In the [Models API Edition](install.md#models-api-edition), administrators manage everything in the web page of LiteLLM. Users have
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

The user has [the API](../users/api.md), and can ask [what is left](../users/api.md#what-is-left).

## Block or delete a key

Do it when a user leaves: in this edition nobody does it for you. In *Virtual Keys*, open the key. The menu of the three dots
has **Block key**, that you can undo, and **Delete key**:

![A key, with what it can still spend, and the menu to block or delete it](../images/litellm-key.png)

## See the spend

*Usage* shows it by day and by model. At the top, choose *Team Usage* to see it by project; the tab *Key Activity* has each
key. It has neither the questions nor the answers.

![The spend of the teams, by day and by model](../images/litellm-usage.png)
