// The types of what the API of queve answers and takes, from its OpenAPI (node scripts/openapi-types.mjs .):
//   node openapi-types.mjs <root> [--check] [<service>…]
// The platform, from config/api/queve-v1.yaml, in frontend/ui-kit/src/openapi.d.ts, which the frame and the pages share; and each
// service whose page has a src/openapi.d.ts already, from its openapi.yaml, in that file, with what it names of the platform.
// With names of services, only those. --check writes nothing: it fails if one is not what this would write.
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import openapiTS, { astToString } from "openapi-typescript";
import { parse } from "yaml";

const [root, ...rest] = process.argv.slice(2);
const check = rest.includes("--check");
const only = rest.filter((word) => word !== "--check");
const COMMAND = "node scripts/openapi-types.mjs .";
const PLATFORM = "config/api/queve-v1.yaml";
const read = (path) => readFileSync(join(root, path), "utf8");
const platform = parse(read(PLATFORM), { merge: true });

/** What `part` names with $ref, in every depth. */
function named(part, found = new Set()) {
  if (Array.isArray(part)) part.forEach((one) => named(one, found));
  else if (part && typeof part === "object") {
    if (typeof part.$ref === "string") found.add(part.$ref);
    Object.values(part).forEach((one) => named(one, found));
  }
  return found;
}

/** The document with only what the types are used for: what each operation takes in its body and what it answers when it goes
 * well, with the components that they name, directly or by others (those of the platform, for a service). Without its
 * parameters (the addresses are written by hand, and a test compares them) nor its refusals (ApiError). */
function used(source, title, { paths, components = {} }) {
  const operation = ({ operationId, requestBody, responses }) => ({ operationId, requestBody,
    responses: Object.fromEntries(Object.entries(responses).filter(([status]) => status.startsWith("2"))) });
  const document = { openapi: platform.openapi, info: { title, version: "1" }, components: {},
    paths: Object.fromEntries(Object.entries(paths).map(([path, methods]) => [path, Object.fromEntries(
      Object.entries(methods).filter(([, one]) => one.responses).map(([method, one]) => [method, operation(one)]))])) };
  // Of the platform, every schema: what the pieces that the pages share name is not always in one of its addresses (FormField).
  const pending = [...named(document), ...(source === PLATFORM ? Object.keys(components.schemas) : []).map((name) => `#/components/schemas/${name}`)];
  for (let ref; (ref = pending.pop()); ) {
    const [, , group, name] = ref.split("/");
    if (document.components[group]?.[name]) continue;
    const found = components[group]?.[name] ?? platform.components[group]?.[name];
    if (!found) throw new Error(`${source} names ${ref}, which is nowhere`);
    (document.components[group] ??= {})[name] = found;
    pending.push(...named(found));
  }
  for (const [group, all] of Object.entries(document.components)) {
    document.components[group] = Object.fromEntries(Object.entries(all).sort(([a], [b]) => (a < b ? -1 : 1)));
  }
  return document;
}

/** Without the lines that say nothing (what there is not, the headers), and with the comments of the data, not those of the
 * operations, which are read in the documentation of the API. */
function short(text) {
  const [head, ...tail] = text.split("\nexport interface components {");
  const [components, ...end] = tail.join("").split("\nexport type $defs");
  const without = (part) => part.replace(/^ *\/\*\*[\s\S]*?\*\/\n/gm, "");
  const lines = [without(head), "\nexport interface components {", components, "\nexport type $defs", without(end.join(""))].join("");
  return lines.replace(/^ *headers: \{\n *\[name: string\]: unknown;\n *\};\n/gm, "").replace(/^ *(\w+)\?: never;\n/gm, "")
    .replace(/^ *parameters: \{\n *\};\n/gm, "").replace(/ +$/gm, "");
}

async function types(source, name, document) {
  const text = short(astToString(await openapiTS(used(source, name, document), { silent: true, emptyObjectsUnknown: true, defaultNonNullable: false })));
  return `// Generated from ${source} by ${COMMAND}: change that one, and run it.\n${text.trim()}\n`;
}

const pages = readdirSync(join(root, "services")).filter((name) => existsSync(join(root, `services/${name}/frontend/src/openapi.d.ts`)));
const targets = [
  ...(only.length ? [] : [["frontend/ui-kit/src/openapi.d.ts", PLATFORM, "queve"]]),
  ...pages.filter((name) => !only.length || only.includes(name))
    .map((name) => [`services/${name}/frontend/src/openapi.d.ts`, `services/${name}/openapi.yaml`, name]),
];
const old = [];
for (const [target, source, name] of targets) {
  const text = await types(source, name, source === PLATFORM ? platform : parse(read(source), { merge: true }));
  if (existsSync(join(root, target)) && read(target) === text) continue;
  if (check) old.push(target);
  else {
    writeFileSync(join(root, target), text);
    console.log(`  ${source}  ->  ${target}`);
  }
}
if (old.length) {
  console.error(`Not up to date with the OpenAPI: ${old.join(", ")}. Run ${COMMAND}, and put it in the commit.`);
  process.exit(1);
}
