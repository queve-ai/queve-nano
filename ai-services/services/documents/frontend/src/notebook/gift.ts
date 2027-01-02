// A quiz in GIFT, the text with questions that Moodle and other virtual campuses import. It is written here from the quiz, and not by a
// model, which forgets to escape what the format reserves or marks another answer.
import type { QuizQuestion } from "./api";

/** A text inside GIFT: with its own marks and the line breaks escaped, and as HTML, where a formula between \( \) is still one. */
function escaped(text: string): string {
  return text.trim().replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/[\\~=#{}:]/g, (mark) => `\\${mark}`).replace(/\s*\n\s*/g, "<br>");
}

/** An explanation, out of the notebook: without the numbers of its sources nor the marks of the text. */
const plain = (text: string) => text.replace(/\s*\[\d+(?:\s*,\s*\d+)*\]/g, "").replace(/\*\*|`/g, "");

export function gift(title: string, questions: QuizQuestion[]): string {
  const width = String(questions.length).length;
  return questions.map((q, i) => {
    const name = `${title} ${String(i + 1).padStart(width, "0")}`;
    const options = q.options.map((option, n) => `\t${n === q.answer ? "=" : "~"}${escaped(option)}`);
    const why = plain(q.explanation).trim();
    return [`::${escaped(name)}::[html]${escaped(q.question)}{`, ...options, ...(why ? [`\t####${escaped(why)}`] : []), "}"].join("\n");
  }).join("\n\n") + "\n";
}

/** The browser saves a text in a file. */
export function save(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** The name of a file: letters, digits and dashes. */
export const fileName = (title: string) => title.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[^A-Za-z0-9]+/g, "-").replace(/^-|-$/g, "").toLowerCase() || "quiz";
