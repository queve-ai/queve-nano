"""The adapter of LibreChat, the chat (docs/design/software-architecture.md, 2.11; docs/design/skills.md, 3): what the
portal reads and writes in it, with functions that receive and return identifiers and dictionaries. It imports no app of the portal; its settings, from
the manifest of the chat (chat/conf.py).

    mongo.py   its database (MongoDB): its users, their sessions, the technical users, what it has, and what the
               purge of the chat chooses and deletes there
    api.py     its API, with credentials of its users signed with its secret: roles, groups, skills, MCP servers,
               agents, the keys of the agents API, the deletion of a user, and of old conversations and files

What the portal asks of it, and what it reads of each answer, is its contract (portal/tests/librechat_contract.py,
against the fake of chat/tests/fakes.py and against the LibreChat of the deployment): it is
what to pass on every update of LibreChat (docs/backlog/calibration-and-updates.md, 2).
"""
