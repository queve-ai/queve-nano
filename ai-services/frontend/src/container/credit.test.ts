// What each one reads of their credit: first what is theirs, and that of the project if it is the one that ends first.
import { expect, it } from "vitest";
import { leftOf } from "./App";

const credit = (limit_remaining: number, limit: number) => ({ limit, limit_remaining, limit_reset: null });

it("is that of the person in the project, if they have one", () => {
  expect(leftOf({ ...credit(0.5, 1), of: "person", own: credit(0.5, 1) }, false)).toBe("Te quedan 0,5 de tus 1 créditos");
});

it("says that the project ends before", () => {
  expect(leftOf({ ...credit(0.2, 50), of: "project", own: credit(0.5, 1) }, false))
    .toBe("Te quedan 0,5 de tus 1 créditos. Al proyecto le quedan 0,2 de 50 créditos, para todos");
});

it("says that it is of everybody, without one of their own", () => {
  expect(leftOf({ ...credit(20, 50), of: "project" }, false)).toBe("Al proyecto le quedan 20 de 50 créditos, para todos");
});

it("says only how much is left in a personal project, and if the platform does not say whose it is", () => {
  expect(leftOf({ ...credit(20, 50), of: "project" }, true)).toBe("Quedan 20 de 50 créditos");
  expect(leftOf(credit(20, 50), false)).toBe("Quedan 20 de 50 créditos");
});
