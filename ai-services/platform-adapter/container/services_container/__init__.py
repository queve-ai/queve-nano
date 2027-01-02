"""The container of the AI services on another platform (docs/design/platform-adapter.md, 6): the services that are chosen, the
adapter inside their process, the sign-in of the people and the frame of their pages (frontend/src/container/).

    settings   those of Django, all from the environment (container/env.example)
    platform   the adapter of this process, and the connection of each service to it
    payers     who pays: the keys that each person gives, one for each project
    signin     the sign-in with Keycloak, and whether an account still counts
    views      what the frame asks, and its page
    texts      what a person reads of all this; the rest is in the frame (frontend/src/container/texts.ts)
"""
