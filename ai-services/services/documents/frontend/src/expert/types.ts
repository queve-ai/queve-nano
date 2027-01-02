// What the app shows of the management of an expert and of a new expert: the answers of the public API
// (services/documents/api/), as expert/api.ts gives them.
import type { Field } from "../forms/types";
import type { DocumentsData } from "../sources/types";

export interface ManageData extends DocumentsData {
  assistant: {
    id: string;
    name: string;
    url: string;
    personal: boolean;
    author: string;
    defaultVisibility: string;
    chatOpen: boolean;
    publicRequested: boolean;
    publicApproved: boolean;
    isDefault: boolean;
    origins: string[];
    instructions: boolean;
  };
  project: { id: string; name: string; url: string; assistants: string };
  form: Field[];
  staff: boolean;
  publicFeature: boolean;
  embed: { script: string; iframe: string } | null;
}

export interface ProjectData {
  project: { name: string; url: string; active: boolean; limit: number | null; used: number | null;
             memberLimit: number | null; memberUsed: number | null };
  offered: boolean;
  canCreate: boolean;
  /** A member who is not an owner: what they create is personal, with the limits of each member. */
  member: boolean;
  membersCreate: boolean;
  form: Field[];
}
