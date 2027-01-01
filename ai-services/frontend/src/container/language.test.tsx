// The language of the frame (LanguageSelect.tsx): what it says in each one, and how a person changes it.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { json, serve } from "@queve/ui-kit/testing";
import { App } from "./App";
import { texts } from "./texts";

const before = document.documentElement.lang;
beforeEach(() => void serve(() => json({ sign_in: "password", person: null })));
afterEach(() => {
  document.documentElement.lang = before;
  document.cookie = "queve_language=; Path=/; Max-Age=0";
  vi.unstubAllGlobals();
});

function at(address: string) {
  const moves = { reload: vi.fn(), replace: vi.fn() };
  vi.stubGlobal("location", Object.assign(new URL(address), moves));
  return moves;
}

it("is chosen in the header, next to the theme, and kept in the cookie that the server reads", async () => {
  const { reload, replace } = at("http://localhost/p/lab/?fixed=");
  render(<App csrf="x" title="Servicios IA" />);
  const select = await screen.findByRole("combobox", { name: "Idioma" });
  expect(select).toHaveValue("es");
  await userEvent.selectOptions(select, "English");
  expect(document.cookie).toContain("queve_language=en");
  expect(reload).toHaveBeenCalledOnce();
  expect(replace).not.toHaveBeenCalled();
});

it("takes away the language of the address, which would win over the cookie", async () => {
  const { reload, replace } = at("http://localhost/?lang=es");
  render(<App csrf="x" title="Servicios IA" />);
  await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Idioma" }), "English");
  expect(replace).toHaveBeenCalledWith("http://localhost/");
  expect(reload).not.toHaveBeenCalled();
});

it("says everything in English when the page is in English", async () => {
  document.documentElement.lang = "en";
  render(<App csrf="x" title="AI services" />);
  expect(await screen.findByLabelText("Password:")).toBeVisible();
  expect(screen.getByRole("combobox", { name: "Language" })).toHaveValue("en");
  expect(texts.left(1234.5, 2000, null)).toBe("1,234.5 of 2,000 credits left");
  expect(texts.left(1, 2, "2027-03-05T12:00:00Z")).toBe("1 of 2 credits left until March 5");
});
