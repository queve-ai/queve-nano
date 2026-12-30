# Applications with their own project

## Why

An application can only spend in the projects that a user already has. If the organization offers one and wants to pay for it, for example a tutor for everybody, there is no good way: either each user spends from their personal project,
or an administrator creates a project and adds every user by hand, with the limit of each one.

## What Changes

```bash
./queve-nano application add tutor --url https://tutor.example.org --own-project --each-user 2 --budget 200
```

- It creates a project for the application, with its name. Each user can spend 2 credits each week, and all of them together 200.
- **Each user joins by themselves**, the first time that they use the application.
- The application only sees that project, and the users are not asked for permission.
- Only the application uses it: the project is not in the page of the projects of the users, they cannot create keys in it, and the other applications do not see it.
- Repeating the command changes the limits, also for who was already using it. What is not said stays as it was.
- Without `--budget` it works, and warns that there is no limit for all of them together.

## Decisions

- **The users are not asked, because the credits are not theirs.** The administrator gives them to the application, and trusts it by registering it. What is of the user is their name and their email, so the command says to the administrator that the application has to tell them.
- **Its own project, or the ones of the user, and not both.** With both, the user would have to be asked, and to understand in which case each one is. If an application changes from one to the other, the users are asked as always.
- **The limit of each user is the one of LiteLLM for the members of a team.** It keeps it once for all of them, so changing it is one request, and there is nothing to repeat for each member.
- **The keys are created as the administrator**, because the members of that project have no permission to do it. LiteLLM still counts what each one spends, because the key has their identifier.
- **The project stays when the application is removed**, with what was spent. If the application is registered again, it goes on with it.

## Discarded

- **A project for each user of the application**: thousands of projects with a single member, and no limit for all of them together.
- **Showing the project to the users**: it is not theirs, and they cannot do anything in it. The application can show what is left with `GET /api/queve/v1/key`.
