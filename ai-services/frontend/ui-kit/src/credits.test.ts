// The credits before the people (docs/design/custom-services.md, 4.6), as the rest of queve writes them: the table
// is shared with the portal (credits.json; portal/tests/test_credits_format.py checks projects/credits.py and
// the copies of portal/static/ against it).
import { describe, expect, it } from "vitest";
import table from "./credits.json";
import { credits, questions, shareOfRemaining } from "./credits";

describe("the credits before the people", () => {
  it("an amount, as in the table shared with the portal", () => {
    expect(table.amounts.map((row) => [row.value, credits(row.value)]))
      .toEqual(table.amounts.map((row) => [row.value, `${row.text} créditos`]));
  });

  it("the part of what is left that something takes, as in the table shared with the portal", () => {
    expect(table.shares.map((row) => [row.cost, row.left, shareOfRemaining(row.cost, row.left)]))
      .toEqual(table.shares.map((row) => [row.cost, row.left, row.text]));
  });

  it("what an amount gives in questions, as in the table shared with the portal", () => {
    expect(table.questions.map((row) => [row.questions, questions(row.questions)]))
      .toEqual(table.questions.map((row) => [row.questions, row.text]));
  });
});
