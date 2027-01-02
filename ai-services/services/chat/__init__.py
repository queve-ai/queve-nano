"""The chat per project (docs/design/custom-services.md, 4.5).

LibreChat has no projects. For the chat, each pair of person and project is a different user:
the portal is the OpenID provider of the chat and gives it one identity per pair, so that the
history, the files and the preferences of the chat are separate in each project without
changing LibreChat. Keycloak still authenticates the person (to the portal).

    api.py        what the page of the chat of a project asks (the page is of the shell: its manifest, [[page]])
    agents.py     the agents of LibreChat of the chat of a project by API, and served.py, that chat
    internal.py   what the Governance asks the chat: the last project whose chat a person entered

The identities (which user of the chat is which person in which project), the OpenID provider of
the chat and who may open the page of the chat of a project are in the Governance (identity/). The
chat runs in the services host (docs/design/software-architecture.md, 2.16), or in the portal that
runs every service (the tests).
"""
