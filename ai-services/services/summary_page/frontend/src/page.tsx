// The page of «Summarize» in each project (<queve-summary-page>), the script of its [[page]]
// (queve-service.toml): the shell of queve mounts it at its address, with the header and the tabs of the project around
// it, and the standalone mode of the SDK (scripts/service-dev.sh run) inside its visual double.
import { defineComponent } from "@queve/ui-kit/component";
import { SummaryPage } from "./SummaryPage";

defineComponent("queve-summary-page", [], (context) => <SummaryPage context={context} />);
