import { expect, it } from "vitest";
import { fileName, gift } from "./gift";

const question = { question: "¿Qué hace {x: 1}?", options: ["a = b", "Suma ~ resta", "#nada", "C:\\temp"], answer: 2, hint: "", explanation: "" };

it("writes every question, with its right answer and what the format reserves escaped", () => {
  const text = gift("Tema 1: bases", [question, { ...question, question: "1 < 2 & 3?", options: ["Sí", "No"], answer: 0, explanation: "Porque **sí** [1, 2].\nFin [3]." }]);
  expect(text).toBe([
    "::Tema 1\\: bases 1::[html]¿Qué hace \\{x\\: 1\\}?{",
    "\t~a \\= b", "\t~Suma \\~ resta", "\t=\\#nada", "\t~C\\:\\\\temp", "}", "",
    "::Tema 1\\: bases 2::[html]1 &lt; 2 &amp; 3?{", "\t=Sí", "\t~No", "\t####Porque sí.<br>Fin.", "}", ""].join("\n"));
});

it("names the questions so that they keep their order", () => {
  const names = gift("Repaso", Array.from({ length: 12 }, () => question)).match(/::Repaso \d+::/g);
  expect(names?.[0]).toBe("::Repaso 01::");
  expect(names).toHaveLength(12);
});

it("gives the file a name that any computer takes", () => {
  expect([fileName("Óptica: repaso nº 1"), fileName("¿?")]).toEqual(["optica-repaso-no-1", "quiz"]);
});
