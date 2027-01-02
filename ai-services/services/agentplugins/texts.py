"""The texts of agentplugins that a person reads: t() says one in the language of each request (queve_common.texts), and later()
marks one of a model, which its form says with t()."""

from queve_common.texts import texts_of

t = texts_of(__file__)


def later(text: str) -> str:
    return text
