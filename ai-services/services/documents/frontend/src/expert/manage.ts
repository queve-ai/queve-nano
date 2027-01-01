// The client of the public API to manage an expert and to create one (docs/design/documents.md, 11.5): its
// settings, what is public, the default expert of the project and deleting it. Only the screens of the
// management load it, in their own chunk.
import { API, fieldErrors, getJSON, pathOf, postJSON } from "@queve/ui-kit/api";
import { collectionOf, type Boot } from "../app/boot";
import { documentRow, managedDocuments } from "../sources/manage";
import { expertApi, type RawExpert } from "./api";
import type { ManageData, ProjectData } from "./types";
import type { Schemas } from "../schemas";

// -- Managing it --------------------------------------------------------------------------------------

/** Everything of the management of the expert: its settings and their form, what is public, the space,
 *  its documents with the state of their last version, and the forms to add them. */
export async function manageData(boot: Boot): Promise<ManageData> {
  const id = collectionOf(boot)!.id;
  const [expert, docs] = await Promise.all([
    getJSON<RawExpert>(`${expertApi(id)}?describe=true`),
    managedDocuments(expertApi(id)),
  ]);
  const page = pathOf(expert.url);
  const settings = expert.settings ?? {};
  const space = expert.space ?? { used_mb: 0, project_mb: 0, limit_mb: null, max_file_mb: 0 };
  const publicFeature = Boolean(boot.features.documents_public);
  return {
    assistant: {
      id, name: expert.name, url: page, personal: expert.personal, author: expert.author ?? "",
      defaultVisibility: String(settings.default_visibility ?? "restricted"), chatOpen: expert.chat_open,
      publicRequested: Boolean(expert.public?.requested), publicApproved: Boolean(expert.public?.approved),
      isDefault: Boolean(expert.default), origins: (settings.embed_origins as string[] | undefined) ?? [],
      instructions: Boolean(settings.instructions),
    },
    project: { id: expert.project.id, name: expert.project.name, url: `/p/${expert.project.address}/`,
               assistants: `/p/${expert.project.address}/experts/` },
    form: expert.form ?? [], upload: docs.forms?.upload ?? [], import: docs.forms?.import ?? [],
    searchNotes: expert.search_notes ?? [], documents: docs.data.map((d) => documentRow(page, d)), folders: docs.folders,
    space: { used: space.used_mb, project: space.project_mb, limit: space.limit_mb, maxFile: space.max_file_mb },
    canAdd: Boolean(expert.can_add), canMakePublic: !expert.personal && publicFeature,
    staff: boot.viewer.staff, publicFeature, embed: expert.public?.embed ?? null,
  };
}

type Values = Record<string, unknown>;

/** What the form of the settings finds wrong, without saving (the notices while typing). */
export async function checkSettings(expert: string, values: Values): Promise<Record<string, { message: string }[]>> {
  return fieldErrors({ expert: (await postJSON<{ fields: Record<string, string[]> }>(`${expertApi(expert)}?validate=true`, values, "PATCH")).fields });
}

export const saveSettings = (expert: string, values: Values): Promise<unknown> => postJSON(expertApi(expert), values, "PATCH");

export const setDefault = (project: string, expert: string | null): Promise<unknown> =>
  postJSON(`${API}/projects/${project}/experts/default`, { expert }, "PUT");

export const decidePublic = (expert: string, decision: "approve" | "reject"): Promise<unknown> =>
  postJSON(`${expertApi(expert)}/public`, { decision });

/** Delete the expert, with its documents (the API asks for its identifier as the confirmation). */
export const deleteExpert = (expert: string): Promise<unknown> =>
  postJSON(expertApi(expert), undefined, "DELETE", { "Queve-Confirm": expert });

// -- A new expert -------------------------------------------------------------------------------------

type RawProject = Schemas["ProjectExperts"];

export async function projectData(project: string): Promise<ProjectData> {
  const p = await getJSON<RawProject>(`${API}/projects/${project}/experts?describe=true`);
  return {
    project: { name: p.project.name, url: `/p/${p.project.address}/`, active: p.project.active, limit: p.project.limit_mb,
               used: p.project.used_mb, memberLimit: p.project.member_limit_mb, memberUsed: p.project.member_used_mb },
    offered: p.project.offered, canCreate: p.can_create, member: p.member, membersCreate: p.members_create, form: p.form ?? [],
  };
}

export async function checkNew(project: string, values: Values): Promise<Record<string, { message: string }[]>> {
  const found = await postJSON<{ fields: Record<string, string[]> }>(`${API}/projects/${project}/experts?validate=true`, values);
  return fieldErrors({ expert: found.fields });
}

/** A new expert: the address of its management. */
export async function createExpert(project: string, values: Values): Promise<string> {
  const created = await postJSON<RawExpert>(`${API}/projects/${project}/experts`, values);
  return `${pathOf(created.url)}manage/`;
}
