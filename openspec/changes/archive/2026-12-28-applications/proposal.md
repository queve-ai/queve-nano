# Applications that spend for people

## Why

An organization wants its own web application next to the chat, with services that use the models. What each person spends there has to come from the budget that they already have. Until now the person
had to create a key and paste it, or the application had to have too much power.

Requirement: PRJ-16, which is new. Issue: #238.

## What Changes

- `./queve-nano application add`, `list` and `remove`. It creates the client in Keycloak and says in which projects it can spend.
- Three addresses in `web`, only in the internal network: the projects of the person, a key of the person in one of them, and which projects were deleted.
- `GET /api/v1/key` also says the person and the project of the key, with an identifier that is never repeated.

## How the person is known

The application sends its own credential and the token of the person, and `web` gives both to the introspection of Keycloak. It rejects a wrong secret, a changed token, one that was issued to another
client, and a person who is disabled. So there is no code here that checks signatures. For that, the client needs a mapper that puts it in the audience of its tokens: Keycloak 26.8 does
not tell a client about the tokens of others.

## Decisions

- **The identifier comes from the one of the project and its date of creation.** Nothing has to be stored nor migrated, and the projects that already exist have one.
- **The password of the administrator of Keycloak is only given to the command that registers**, and the service goes on being able only to read people.
- **Changing an application does not end the sessions of who has entered**, nor changes its secret.
- **When what is allowed changes, all its keys end.** It asks for others, as with any error 401.

## Discarded

- **One key of the application, with the field `user`.** LiteLLM treats it as a customer with another budget, and does not check the one of the person.
- **The sign-in by tokens of LiteLLM.** It is of its commercial edition.
- **The same secret for all the keys, as the chat has.** The application could use the key of anybody, also of who has never entered.
- **Removing an application from the page of the person.** It also has to end its session in Keycloak. It can be a second step.
