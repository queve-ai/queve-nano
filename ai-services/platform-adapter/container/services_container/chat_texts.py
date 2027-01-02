"""What LibreChat says to the person that is of this place (chat_setup.py), instead of what it says in queve: where the models are is
not known here, and some things of the chat of queve are missing."""

from queve_common.texts import constants, texts_of

t = texts_of(__file__)

__getattr__ = constants(t, {
    "CHAT_LABEL": "Chat",
    "CHAT": "General conversation.",
    "CHAT_WITH_SKILLS": "General conversation, with the skills of the project.",
    "REASONING_LABEL": "Chat with the reasoning model",
    "REASONING": "For hard questions and programming. Slower.",
    "WELCOME": ("Chat of {{user.name}}. The conversations and the consumption of this chat belong to that project; to use another, go back to your "
                "projects with the link above. Here there is no voice, no web search and no search in long documents: a document goes in whole, "
                "as text. The answers may contain errors; check them before you use them."),
    "TERMS_TITLE": "Terms of use of the chat",
    "TERMS": (
        "## Terms of use\n"
        "\n"
        "- You are going to interact with an **artificial intelligence** system. Its answers are generated automatically and may be\n"
        "  wrong or incomplete.\n"
        "- Whoever runs the platform decides which models there are and where they run: some may belong to other companies. Do not enter personal\n"
        "  data of other people or confidential information.\n"
        "- The conversations and the files that you upload are kept only so that you can read them again, and they are deleted automatically after\n"
        "  {days} days without use.\n"
        "- If you leave the project, your chat in it is deleted after 30 days, unless you come back before.\n"
        "- An **MCP server** is an external service: what you write in a conversation that uses it may reach it.\n"),
})
