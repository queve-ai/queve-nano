"""The texts of media that a person reads: t() says one now, and later() one of a module or of a form, when it is read, in the
language of each request (queve_common.texts)."""

from django.utils.functional import lazy
from queve_common.texts import texts_of

t = texts_of(__file__)
later = lazy(t, str)
