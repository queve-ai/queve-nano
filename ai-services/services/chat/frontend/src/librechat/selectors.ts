// What the scripts of queve use of the page of LibreChat, in one place (docs/backlog/calibration-and-updates.md, 2):
// <queve-chat> (src/chat_frame/), in the page of the chat of a project, and the script that LibreChat loads before its
// own code (src/chat_attach/; docker/chat/Dockerfile). LibreChat does not promise any of them: if it changes one, the
// scripts stop working without an error, so tests/e2e/portal/test_librechat_page.py checks each of them at every
// update of LibreChat.

/** The box of the chat, where the message is written. */
export const BOX = "#prompt-textarea";
/** Something modal (the terms, a dialog) hides the rest of the page with this. */
export const HIDDEN = "[aria-hidden=true]";
/** The search of the list of $ (the skills, SkillsCommand), open over the box. */
export const SKILLS_SEARCH = ".popover input";
export const SKILLS_LIST = ".popover";

/** The button «+» of the box, that opens the menu to attach, and that menu (a dialog with its list). */
export const ATTACH_BUTTON = '[data-testid="composer-palette-button"]';
export const ATTACH_MENU = '[role="dialog"]:has([id^="composer-palette-list-"])';
/** A row of the menu to attach (its key, such as local:unified, local:file_search or local:image), the one of the file
 *  search, and the cell selected with the keys. */
export const ATTACH_ROW = "[data-row-key]";
export const ROW_KEY = "data-row-key";
export const ROW_KEYS = /^(local|sharepoint):[a-z_]+$/;
export const FILE_SEARCH_ROW = '[data-row-key$=":file_search"]';
export const SELECTED_CELL = '[role="gridcell"][aria-selected="true"]';
/** The file input of LibreChat. */
export const FILE_INPUT = "input[type=file]";

/** The turns of the conversation, with their text. */
export const TURNS = ".user-turn, .agent-turn";

/** Its startup configuration (the model specs, the entries of the selector), asked with its token. */
export const CONFIG = /\/api\/config(?:\?|$)/;
/** Its session: 200 with a token, or 200 without one when there is none. */
export const REFRESH = "api/auth/refresh";
/** The login of the chat (through the portal), and a new conversation. */
export const LOGIN = "oauth/openid";

/** What it keeps in localStorage: the setup of the conversation open, the last model chosen of each endpoint and its
 *  theme («light», «dark» or «system»), with the class «dark» of <html>. */
export const LAST_SETUP = "lastConversationSetup_0";
export const LAST_MODEL = "lastSelectedModel";
export const THEME_KEY = "color-theme";
export const DARK = "dark";
/** What a person wrote and did not send, by the beginning of its keys in localStorage: the text of the box and its files.
 *  LibreChat takes them away only in its own sign-out, which queve does not use. */
export const DRAFTS = ["textDraft_", "filesDraft_"];
