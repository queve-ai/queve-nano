// page.js: the component of the pages of the experts and the notebooks of a project and of «Experts» of the
// administration (<queve-experts view="experts|notebooks|admin">), which the shell of queve mounts at the addresses that
// the manifest of the documents declares (services/documents/queve-service.toml, [[page]]).
import { createElement } from "react";
import { defineComponent } from "@queve/ui-kit/component";
import { AdminExpertsPage } from "./lists/AdminExpertsPage";
import { ExpertsPage } from "./lists/ExpertsPage";
import { NotebooksPage } from "./lists/NotebooksPage";

defineComponent("queve-experts", ["view"], (context, { view }) =>
  (view === "notebooks" ? createElement(NotebooksPage, { context })
    : view === "admin" ? createElement(AdminExpertsPage, { context }) : createElement(ExpertsPage, { context })));
