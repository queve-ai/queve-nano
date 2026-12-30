# The same in every address

## Why

Two corrections of 0.11.0 did not work in all the cases. It was seen on a real deployment, after the upgrade:

- A model whose machines are off answers 503 in the chat and in the embeddings, but the images and the speech still said that it was forbidden. The gateway changed the error after the failure, and **LiteLLM ignores that change in some addresses**. The same happened with the faults of the key of a connection.
- The longest conversation was still empty in some models. **LiteLLM answers the length of one machine in all the ones that have the same model**, also in the ones that do not have it written. So the platform believed that it was there, and never wrote it. Reproduced: two machines with the same model, one written, and the answer has it in both.

## What Changes

- The gateway looks at whether the machines of a model are away before it starts the request, and not after the failure. It is the same in all the addresses.
- When the key of a connection is rejected, the error itself is changed, and also what the gateway returns.
- With the length of a model, the platform writes a field of its own, `node_context`, that LiteLLM does not share. If it is not there, it writes both. The ones that were empty are filled by themselves.

## Known

- In the transcriptions, LiteLLM does not pass on `Retry-After`.
