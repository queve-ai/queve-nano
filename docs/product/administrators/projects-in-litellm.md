# Projects and keys in LiteLLM

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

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

If you are several administrators, create in *Internal Users* one for each, with the role *Proxy Admin* and a password.

## Create a project

A project is a **team** of LiteLLM. In *Teams*, create one, with its name, the models that it can use, its budget and how
often it is renewed. The budget is in credits, that LiteLLM shows as dollars.

## Create a key

In *Virtual Keys*, create one for each user or program, in the team of its project. It can also have a budget of its own, inside the one
of the project. LiteLLM only shows the key once: copy it, and send it by a private way.

With the key, users have [the API](../users/api.md), and can ask [what is left](../users/api.md#what-is-left).

## Block or delete a key

In *Virtual Keys*, open the key. Do it when a user leaves: in this edition nobody does it for you.

## See the spend

*Usage* shows it by day, by model, by team and by key. It has neither the questions nor the answers.
