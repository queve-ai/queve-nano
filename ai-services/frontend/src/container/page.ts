// What the frame knows of a page of a service and of its project: the same shapes that the platform of queve gives.
import type { Answer, Schemas } from "@queve/ui-kit/answers";

/** A page that a service declares in its manifest ([[page]] of queve-service.toml): its address, under a project, and its component, defined
 * by its script. */
export type ServicePage = Answer<"/shell">["pages"][number];

export type ProjectHead = Schemas["ProjectHead"];
