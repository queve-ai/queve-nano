import { expect, test } from "vitest";

import { attributesOf } from "./shell";

test("the address gives the attributes of the component, and none that runs code", () => {
  const query = new URLSearchParams("project=p1&element=x-page&expert=norms&onfocus=alert(1)&OnClick=alert(1)&style=color:red&autofocus=");
  expect(attributesOf(query)).toEqual([["expert", "norms"], ["autofocus", ""]]);
});
