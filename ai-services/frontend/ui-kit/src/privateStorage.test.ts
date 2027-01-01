import { beforeEach, describe, expect, it, vi } from "vitest";
import { forget, KEPT, keepFor } from "./privateStorage";

const DRAFTS = ["textDraft_", "filesDraft_"];
const keys = () => Object.keys(localStorage).sort();

beforeEach(() => localStorage.clear());

describe("what is of the person and not of the browser", () => {
  it("stays for the same person, and goes when another one comes", () => {
    keepFor("ana", DRAFTS);
    localStorage.setItem("textDraft_new", "x");
    localStorage.setItem("queve-theme", "dark");
    keepFor("ana", DRAFTS);
    expect(localStorage.getItem("textDraft_new")).toBe("x");
    keepFor("luis", DRAFTS);
    expect(keys()).toEqual([KEPT, "queve-theme"]);
  });

  it("goes if nobody knows whose it is", () => {
    localStorage.setItem("filesDraft_new", "x");
    keepFor("ana", DRAFTS);
    expect(keys()).toEqual([KEPT]);
  });

  it("goes if the page does not know who the person is", () => {
    keepFor("", DRAFTS);
    localStorage.setItem("textDraft_new", "x");
    keepFor("", DRAFTS);
    expect(keys()).toEqual([KEPT]);
  });

  it("goes at the sign-out, of every page that kept something, and nothing else does", () => {
    keepFor("ana", DRAFTS);
    keepFor("ana", ["notes_"]);
    for (const key of ["textDraft_a", "notes_b", "queve-theme", "side:width"]) localStorage.setItem(key, "x");
    forget();
    expect(keys()).toEqual(["queve-theme", "side:width"]);
    forget();
  });

  it("breaks nothing with what it cannot read, or without storage", () => {
    localStorage.setItem(KEPT, "{");
    forget();
    expect(keys()).toEqual([]);
    vi.stubGlobal("localStorage", undefined);
    keepFor("ana", DRAFTS);
    forget();
    vi.unstubAllGlobals();
  });
});
