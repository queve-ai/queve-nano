// What an address of the API answers and takes, from the types that scripts/frontend.sh types writes of its OpenAPI
// (openapi.d.ts, never by hand): Answer<"/me/frame">, Body<"/projects", "post">. A service names its own with
// AnswerOf<paths, …> and BodyOf<paths, …>, over the paths of its own openapi.d.ts.
import type { components, paths } from "./openapi";

type Content<T> = T extends { content: { "application/json": infer Json } } ? Json : void;

export type AnswerOf<Paths, Path extends keyof Paths, Method extends keyof Paths[Path]> =
  Paths[Path][Method] extends { responses: infer All } ? Content<All[keyof All]> : never;

export type BodyOf<Paths, Path extends keyof Paths, Method extends keyof Paths[Path]> =
  Paths[Path][Method] extends { requestBody?: infer Taken } ? Content<NonNullable<Taken>> : never;

type Gets = { [Path in keyof paths]: paths[Path] extends { get: unknown } ? Path : never }[keyof paths];

/** What a GET of the platform answers. */
export type Answer<Path extends Gets> = AnswerOf<paths, Path, "get" & keyof paths[Path]>;

/** What another method answers: Done<"/admin/tokens", "post">. */
export type Done<Path extends keyof paths, Method extends keyof paths[Path]> = AnswerOf<paths, Path, Method>;

/** What it takes. */
export type Body<Path extends keyof paths, Method extends keyof paths[Path]> = BodyOf<paths, Path, Method>;

export type Schemas = components["schemas"];
