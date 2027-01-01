"""What a person reads that the frame does not write itself (frontend/src/container/texts.ts), in one place."""

import os

from queve_common.texts import constants, texts_of

t = texts_of(__file__)

__getattr__ = constants(t, {
    "NO_KEY": "You do not have a valid key in that project: paste it in «Your projects».",
    "KEY_OF_ANOTHER": "That key belongs to another person: use one made with your account.",
    "NO_KEYS_HERE": "Keys of projects are not used here.",
    "SIGNED_OUT": "You have not signed in, or your session has ended: reload the page to sign in.",
    "KEY_WITHOUT_PROJECT": "That key does not belong to any project.",
    "NOT_YOURS": "You are not in that project, or it no longer exists. Ask one of its owners to add you.",
    "WRONG_PASSWORD": "That password is not valid.",
    "NEEDS_JAVASCRIPT": "This page needs JavaScript.",
    # Above the page of what the platform only makes in batches (jobs/away.py), before anything is ordered.
    "WAITS": ("The platform does it when it has room: it can take minutes or hours. If it has had none in 7 days, the order fails and "
              "you can repeat it."),
    # How a service is, by the models that answer now (availability.py).
    "NOT_INSTALLED": "This platform has no model for this.",
    "STOPPED_NOW": "No GPU has the model of this service now. You can see what you have here, but nothing will be answered until there is one.",
    "DONE_LATER": "No GPU has the model of this service now. You can order it all the same: it will be done when there is one.",
    "WORSE_EMBEDDING": "Without the model that searches by meaning, only what is said with the same words is found.",
    "WORSE_RERANK": "Without the model that puts in order what is found, the answers may leave out the best passages.",
    "WORSE_TTS": "There is no voice: neither audio nor narration.",
    "WORSE_MUSIC": "There is no background music.",
    "WORSE_REASONING": "There is no reasoning model.",
    "WORSE_STT": "There is no dictation.",
    "WAITS_FOR_A_GPU": "It waits for a GPU with its model. You do not have to do anything: it will be done when there is one.",
    "SIGNED_OUT_INSIDE": "You have not signed in, or your session has ended.",
    "SIGN_IN_AGAIN": "Sign in again",
    "TO_THE_PROJECTS": "See your projects",
    "NOBODY_PAYS": "It is not known who pays for this request: open the page again from your project.",
    # Why a job stops: its page shows it.
    "WORK_WITHOUT_KEY": "The key that paid for this job is no longer valid.",
    "WORK_WITHOUT_PERSON": ("The key that paid for this job is no longer valid, and another cannot be asked for until you sign in: sign "
                            "in and order it again."),
    "WORK_MAYBE_PAID": ("The key that paid stopped being valid before the video was done. It has not been ordered again, because it may "
                        "have been charged already. Order it again, if you still want it."),
    "WORK_OUT_OF_PROJECT": "You can no longer pay with that project, or it no longer exists.",
    "WORK_REFUSED": "The platform does not let that model be used with the key that pays for this job.",
    "WORK_UNANSWERED": "The models have not answered in several hours.",
    "WORK_NOT_TAKEN": "The model has not accepted the order: {}",
    "WORK_WITHOUT_ROOM": "The platform has had no room to do it in 7 days. Order it again, if you still want it.",
    "WORK_STOPPED_THERE": "The platform has cancelled the order.",
    "WORK_LOST": "The platform no longer has what it was ordered.",
    "WORK_WITHOUT_TOOL": "«{}» is missing here, which does that step: whoever administers this place adds it.",
    "SERVICE_FAILED": "The service has failed to prepare the result.",
    "SERVICE_GONE": "The service that did this job is no longer here.",
    # The name of the place in its pages, without another one (SERVICES_TITLE).
    "TITLE": "AI services",
})


def title() -> str:
    """The name of the place: the one of the installation (SERVICES_TITLE), or ours in the language of who reads."""
    return os.environ.get("SERVICES_TITLE") or t("AI services")
