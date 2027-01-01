// The thumbnails of the attached images, in the chat of a project (Dockerfile; docs/design/addresses.md, 6). LibreChat
// v0.8.9 keeps the address of an image from its root (/images/<person>/<file>) and only the images of the messages get
// its base: a file that comes back with the draft of a conversation, those of the panel of files, those of a message
// waiting for its turn and those of a message being changed ask for it without the base, and show a broken image.
// And its server denies every image that comes through the proxy, those of the messages too.
// The build fails if the code of LibreChat has changed shape.
import { readdirSync, readFileSync, writeFileSync, rmSync } from "node:fs";
import { gzipSync } from "node:zlib";

const dir = "/app/client/dist/assets";
const name = "[A-Za-z_$][A-Za-z0-9_$]*";
// A path from the root gets the base of the page, /p/<project>/chat/app/ (its <base>); the rest stays as it is.
const based = (path) => "((p)=>typeof p==`string`&&p.startsWith(`/images/`)"
  + `?new URL(p.slice(1),document.baseURI).pathname:p)(${path})`;
const patches = [
  { what: "the files of the box and of a message", times: 2, pattern: `(\\?\\?${name}\\.preview\\?\\?)(${name}\\.filepath)(,onDelete:)` },
  { what: "the panel of the files", times: 1, pattern: `(\`img\`,\\{src:)(${name}\\.filepath)(,alt:\`\`)` },
  { what: "a message that waits for its turn", times: 1, pattern: `(\\{url:)(${name}\\.filepath)(,className:)` },
];

// The server too: the proxy takes the prefix of the project off, so that an image arrives as /images/…, and LibreChat
// looks for it under its base (/chat, of DOMAIN_CLIENT) to know whose it is, and denies them all (403). It is looked for
// also without the base, as LibreChat itself does with the avatars; who may see it is decided as before.
const server = "/app/packages/api/dist/index.cjs";
const asked = "parseImagePath(req.originalUrl, deps.getBasePath())";
const code = readFileSync(server, "utf8");
if (code.split(asked).length !== 2) throw new Error("the authorization of the images: not found once");
writeFileSync(server, code.replace(asked, `(${asked} ?? parseImagePath(req.originalUrl, ""))`));

const changed = new Set();
for (const { what, times, pattern } of patches) {
  let found = 0;
  for (const file of readdirSync(dir).filter((f) => f.endsWith(".js")).map((f) => `${dir}/${f}`)) {
    const source = readFileSync(file, "utf8");
    const next = source.replace(new RegExp(pattern, "g"), (_, before, path, after) => {
      found += 1;
      return before + based(path) + after;
    });
    if (next === source) continue;
    writeFileSync(file, next);
    changed.add(file);
  }
  if (found !== times) throw new Error(`${what}: found ${found} times, not ${times}`);
}
for (const file of changed) {
  rmSync(`${file}.br`, { force: true });
  writeFileSync(`${file}.gz`, gzipSync(readFileSync(file), { level: 9 }));
  console.log(file);        // the Dockerfile gives them to the user of the chat
}
