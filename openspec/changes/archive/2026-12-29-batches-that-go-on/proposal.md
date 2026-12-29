# Batches that go on, and people that leave

## Why

Several applications have used the platform together, and found what they need from it:

- **A batch depends on the key that created it.** An application renews its keys every day, and the previous one ends in 10 minutes. The batch ended as `failed`, and asking for it again paid twice for what was half
  done. With a video it was worse: the platform waited 10 minutes for the engine and asked for the same video again.
- **A batch that waits for its budget does not say it.** It looks as if it was working.
- **A batch cannot be deleted.** What a person wrote stays 7 days.
- **The models that order what a search finds, or that classify a text, cannot be used from outside.** A node can have them, and the entry point does not let their requests in.
- **Images, speech and music only work in batches**, because their engines do not give priority to anybody. That depends on each platform, and most applications that make images or read aloud do not use batches. A person also cannot see, without programming, what the platform can do.
- **An application does not know who has left** until they sign in again, which may never happen.

## What Changes

- When an application asks for another key, its batches go on with it. If its keys are ended, or the person or the project are no longer active, they stop as before: that is how a stolen key is cut.
- The object of a batch has `paused`, with a reason and when it tries again.
- `DELETE /v1/batches/{id}`, for a batch that has ended.
- The entry point has `/v1/rerank` and `/v1/systemone`, with the keys, the budgets and the price by token of the others.
- The entry point also has `/v1/images/generations`, `/v1/images/edits` and `/v1/audio/speech`. An administrator can leave a model only for batches, with `--only-batches`, and `GET /api/v1/models` says it.
- The page `/help` is now `/start`: it says what can be done with the edition, takes the users to their projects, and shows, for a key, what can be done, at once or in a batch, and with which models.
- `/v1/decisions`, the path of OpenAI for classifying. A reranker or a classifier in llama.cpp is not registered as a provider like OpenAI, which would reject them.
- `POST /applications/people/check` says who is active, and in which of the projects of the application.

- **BREAKING**: the addresses are `/api/openai/v1`, for what OpenAI also has, and `/api/queve/v1`, for what it does not. `/v1` and `/api/v1` no longer exist in the entry. In the internal network, the ones of each service do not change.

## Discarded

- **Batches that only depend on the person and the project**, without any key: LiteLLM charges and limits by key, and a person could not stop a batch by deleting it.
- **Another status**, such as `paused`: the libraries of OpenAI do not know it.
- **A lower priority and price for them in the flexible class**: LiteLLM does not pass the priority to the engine, so nobody would give way.
- **Keeping the previous addresses too**: there would be two for each thing. While the version is 0, the API can change.
- **Video at once**: it takes minutes. OpenAI also makes it as a work that is asked about later, and that is what a batch does.
- **Images at once only if the administrator allows it**: everything is on by default, and most platforms have few users.
- **The members of a project**: an application would receive people who have never used it.

## Impact

A column in the table of the batches. During an upgrade, for some seconds, an application that asks for a key can receive a 503 and has to repeat it.
