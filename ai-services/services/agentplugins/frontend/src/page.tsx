// The pages of the skills and of the MCP servers of a project (<queve-skills view="list|form" name="…"> and
// <queve-connectors view="list|form" connector="…">), the script of their [[page]] (queve-service.toml): the shell of queve
// mounts each element at its addresses, with the header and the tabs of the project around it, and the standalone mode of
// the SDK (scripts/service-dev.sh run) inside its visual double.
import { defineComponent } from "@queve/ui-kit/component";
import { ConnectorForm, ConnectorsPage } from "./ConnectorsPage";
import { SkillForm, SkillsPage } from "./SkillsPage";

defineComponent("queve-skills", ["view", "name"], (context, { view, name }) =>
  (view === "form" ? <SkillForm context={context} name={name} /> : <SkillsPage context={context} />));
defineComponent("queve-connectors", ["view", "connector"], (context, { view, connector }) =>
  (view === "form" ? <ConnectorForm context={context} id={connector} /> : <ConnectorsPage context={context} />));
