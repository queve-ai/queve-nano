# Design

## Decisions

- **Each recipe is a Compose file apart**, because an engine usually runs on another machine
  than the platform.
- **vLLM starts with priority scheduling.** Without it, it rejects the requests of the
  flexible and batch classes.
- **SGLang needs three options**: priority scheduling, the lowest number first as in vLLM,
  and 0 as the default value. Without the last one, the requests without priority, which are
  the interactive ones, are the last (read in its source code).
- **llama.cpp has no priorities**: it answers in order of arrival. Its recipe serves 8
  requests at the same time, more than the 4 that the batches send, so that a batch never
  fills it. Limiting the flexible ones in the gateway would need own code, and is not done.
- **The engine needs a key and does not publish its port on every interface.** The address
  to listen on is a parameter without a default value.
- **The tests are the same for every engine**, against a real one: it answers, asks for the
  key, has health and metrics, and the most urgent requests go first.

## Risks / Trade-offs

- The development machines have no GPU, so no recipe has run on one. Continuous integration
  only starts llama.cpp, behind the gateway, and checks that the others are valid.

## Measured

On CPU, with SmolLM2-135M and the engine full. The batches arrive first, then the flexible
requests, and then the interactive ones. Median of the seconds until the first word:

| Engine | Interactive | Flexible | Batch |
|---|---|---|---|
| vLLM 0.35.0, 8 requests of each class, one at a time | 6.8 | 18.5 | 30.2 |
| SGLang 1.0.0, 12 of each class, 2 at a time, median of 5 runs | 3.9 | 11.2 | 18.5 |
| llama.cpp b13642, 12 of each class, 4 at a time | 3.0 | 2.2 | 1.1 |

SGLang has its image for CPU one version behind the one for GPU, 1.0.1, which is the one of
the recipe. It needs a processor with AVX-512.
