# Design

## Context

Tried with LiteLLM 1.115.0:

- an alias changes through the administration API in about 0.1 s, without a restart, and
  the change survives one;
- an alias can be hidden from the list of models and still work;
- a team that is granted an alias cannot use its exact model: they are separate grants;
- a priority set in a deployment reaches the engine;
- a hook can answer 404 with the name of the successor;
- answers carry the internal address of the engine in the header
  `x-litellm-model-api-base`.

## Decisions

### What is expensive to change later

- **The names of the aliases:** `llm-chat`, `llm-agent`, `llm-reasoning` and `llm-small`
  by default, with the suffixes `-next`, `-preview` and `-batch`. Applications write them
  in their code.
- **The file is declarative.** It says how things must be, not what to do:

  ```yaml
  models:
    qwen3-8b:
      endpoint: http://vllm:8000/v1
      price: {input: 0.2, output: 0.6}   # credits per million tokens
      parallel: 16
    qwen4-8b:
      endpoint: http://vllm-2:8000/v1
      price: {input: 0.2, output: 0.6}
  aliases:
    llm-chat:
      model: qwen3-8b
      next: {model: qwen4-8b, date: 2027-02-01}
  retired:
    qwen2-7b: {successor: qwen3-8b, date: 2027-01-15}
  ```

  The operations of the requirements are edits of this file: *announce* adds `next`,
  *switch* changes `model`, *promote* removes `preview`, and *retire* adds to `retired`.
  To roll back, restore the previous version of the file and apply it.

### The rest

- **The file is sent to the command** (`nano models apply < models.yaml`, inside the
  container), because a Compose file published in a registry cannot mount files of the
  machine. `nano` keeps the last one applied.
- **An announced date does not switch the model by itself.** The administrator applies the
  change. Only the end of what is already announced is automatic: retirements, the hidden
  names after 14 days and the previous grants after 30. The `worker` checks them every hour.
- **`apply` only touches what it created.** Models added by hand in the interface of
  LiteLLM stay, and `plan` lists them.
- **`apply` refuses a model without a price**, and the reuse of an exact name for a
  different model.
- **The hook asks `nano` for the retired names** and remembers the answer for a minute. If
  `nano` does not answer, requests continue.
- **The entry point removes the header** with the address of the engine.
- **The models page is public** and has nothing private: neither addresses nor teams.

## Risks / Trade-offs

- **The priority has to be measured with a real vLLM on a GPU**, and the development
  machines have none. The tests check that the priority reaches the engine; the behaviour
  under load stays marked as not verified until it is measured.
- The names of the options of LiteLLM change often. An integration test covers each
  operation against the real gateway.
