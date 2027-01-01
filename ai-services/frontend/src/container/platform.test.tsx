// The links to the platform where the services are: only where the installation says it.
import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { json, serve } from "@queve/ui-kit/testing";
import { App } from "./App";
import { texts } from "./texts";

const STATE = { sign_in: "keycloak", person: { name: "Eva" }, gone: [], gives_keys: false, keys_url: "", services: [], capabilities: [],
  projects: [{ id: "0000000001", uid: "u-1", name: "Lab", personal: false, limit: null, refusal: "", lacking: {} }] };

const open = (platform: object) => {
  serve((request) => (request.url === "/frame/state" ? json({ ...STATE, ...platform }) : undefined));
  window.history.replaceState(null, "", "/p/0000000001/");
  render(<App csrf="csrf-1" title="AI services" />);
};

it("leads to the projects of the platform and to the page of this one", async () => {
  open({ platform: { projects: "https://ai.example.org/portal", project: "https://ai.example.org/portal/projects/{project}" } });
  expect(await screen.findByRole("link", { name: texts.platformProject })).toHaveAttribute("href", "https://ai.example.org/portal/projects/u-1");
  expect(screen.getByRole("link", { name: texts.projects.title })).toHaveAttribute("href", "https://ai.example.org/portal");
});

it("has no links to a platform when the services are alone", async () => {
  open({ platform: { projects: "", project: "" } });
  await screen.findByText("Eva");
  expect(screen.queryByRole("link", { name: texts.platformProject })).toBeNull();
});
