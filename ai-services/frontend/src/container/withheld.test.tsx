// What the owners of a project do not let its consumers use is not shown; what cannot be used for another reason is, with the reason.
import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { json, serve } from "@queve/ui-kit/testing";
import { App } from "./App";

const service = (id: string, name: string) => ({ id, name, note: "", pages: [], own: `/p/:project/${id}/` });

it("does not show what the consumers may not use", async () => {
  serve((request) => (request.url === "/frame/state" ? json({
    sign_in: "keycloak", person: { name: "Eva" }, gone: [], gives_keys: false, keys_url: "", capabilities: [],
    services: [service("experts", "Experts"), service("chat", "Chat"), service("speech", "Speech")],
    projects: [{ id: "0000000001", uid: "u-1", name: "Lab", personal: false, limit: null, refusal: "",
                 lacking: { chat: "Ask an owner.", speech: "It does not allow the model." }, withheld: ["chat"] }],
  }) : undefined));
  window.history.replaceState(null, "", "/p/0000000001/");
  render(<App csrf="csrf-1" title="AI services" />);
  expect(await screen.findByText("Experts")).toBeVisible();
  expect(screen.getByText("It does not allow the model.")).toBeVisible();
  expect(screen.queryByText("Chat")).toBeNull();
});
