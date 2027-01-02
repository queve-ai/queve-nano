// The data of the API of this service, by their name in its OpenAPI (openapi.yaml, and openapi.d.ts, which
// scripts/frontend.sh types writes of it).
import type { components } from "./openapi";

export type Schemas = components["schemas"];
