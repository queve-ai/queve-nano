# Design

## Context

Tried with LiteLLM 1.115.0 and a fake engine:

- an alias changes at once, without a restart, and the change survives one;
- a team with access to an alias keeps it when the model of the alias changes. Only the
  grants of exact models would have to be updated;
- a retired name can become a hidden alias of its successor;
- a hook that runs before calling the engine can set the priority and the price of that
  request, also through an alias, and the spend of the team adds up exactly;
- without the hook, anybody can raise their own priority through `extra_body`;
- LiteLLM already rejects a request that brings its own price.

## Decisions

- **The class is a field of the request, not another model.** It is the field that OpenAI
  uses, so its libraries have it. The alternative, a `-batch` twin of each model, means
  maintaining every model twice by hand.
- **One hook for the priority and the price**, for all the classes. The price is the one of
  the model multiplied by `FLEX_PRICE`, 0.5 by default, so a new model needs nothing.
- **The priorities are 0, 10 and 20**, with room for others in between. In vLLM the lowest
  number goes first.
- **The hook removes any other priority** that comes in the request.
- **An unknown class is served as interactive**, at the normal price, except `batch`, which
  is rejected with an explanation: if it could be asked for directly, everybody would do it
  to pay less.
- **LiteLLM is the source of the models and the aliases.** Its interface has what is needed,
  and it stores the credentials of the providers. A file in git would duplicate it, and
  could not hold those credentials.
- **The alias of the trial is created through the API**, at the first start. LiteLLM does not
  allow changing from its interface an alias that is in the configuration file.
- **Only the engines that order by priority receive it**, which are the models added with
  `hosted_vllm/`. An external provider rejects a field that it does not know, and may have a
  flexible class of its own.
- **Teams are granted aliases**, not exact models, unless they need one.
- **The entry point removes the header** with the address of the engine.

## Risks / Trade-offs

- **The priority has to be measured with a real vLLM on a GPU.** The tests check that it
  reaches the engine. Until it is measured, the guide says so. An engine without priorities,
  such as llama.cpp, ignores it: the flexible class is only cheaper there.
- vLLM rejects any priority if it does not use priority scheduling. The guide says how to
  start it.
- The history of the models is in the database of LiteLLM, and not in git. Its backup is
  the way to recover it.
- The hook depends on internal parts of LiteLLM: an integration test covers it, and an
  upgrade of LiteLLM has to pass it.
