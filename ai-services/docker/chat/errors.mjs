// What the platform refuses, in its own words (Dockerfile). LibreChat v0.8.9 says first that the model could not answer, with the number of
// the error, and then the reason, with the number again. Of a limit that has run out (422), of a model without a machine (503) and of a chat
// that is no longer offered (403 and 404), the reason is already written for the person: only it is shown.
// The build fails if the code of LibreChat has changed shape.
import { readdirSync, readFileSync, writeFileSync, rmSync } from "node:fs";
import { gzipSync } from "node:zlib";

const dir = "/app/client/dist/assets";
const name = "[A-Za-z_$][A-Za-z0-9_$]*";
const pattern = new RegExp(
  `(let (${name})=${name}\\(${name},\`status\`\\),${name}=.{0,160}?com_error_upstream_model_status\`,\\{0:\\2\\}\\);)`
  + `(return\\(0,${name}\\.jsx\\)\\(${name},\\{)headline:(${name}),detail:(${name}\\(${name},\`message\`\\)),`, "g");
let found = 0;
for (const file of readdirSync(dir).filter((f) => f.endsWith(".js")).map((f) => `${dir}/${f}`)) {
  const source = readFileSync(file, "utf8");
  const next = source.replace(pattern, (_, before, status, call, headline, message) => {
    found += 1;
    return `${before}let said=${message},ours=[403,404,422,503].includes(Number(${status}))&&/^\\d{3} ./.test(said??\`\`);`
      + `${call}headline:ours?said.slice(4):${headline},detail:ours?void 0:said,`;
  });
  if (next === source) continue;
  writeFileSync(file, next);
  rmSync(`${file}.br`, { force: true });
  writeFileSync(`${file}.gz`, gzipSync(readFileSync(file), { level: 9 }));
  console.log(file);        // the Dockerfile gives them to the user of the chat
}
if (found !== 1) throw new Error(`the error of the model: found ${found} times, not 1`);
