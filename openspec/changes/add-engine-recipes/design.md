# Design

## Decisions

- **Each recipe is a Compose file apart**, because an engine usually runs on another machine
  than the platform.
- **vLLM starts with priority scheduling.** Without it, it ignores the priority of the
  flexible and batch classes.
- **The engine needs a key and does not publish its port on every interface.** The address
  to listen on is a parameter without a default value.
- **The recipe of vLLM is not verified until it runs on a GPU.** The guide says so, with the
  hardware on which it has been tried.

## Risks / Trade-offs

- The development machines have no GPU. Continuous integration only checks that the recipe
  of vLLM is valid, and starts the one of llama.cpp on CPU.
