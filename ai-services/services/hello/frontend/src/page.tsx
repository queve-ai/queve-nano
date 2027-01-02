// The page of «Saludos» in each project (<queve-hello>), the script of its [[page]] (queve-service.toml): the shell of
// queve mounts it at its address, with the header and the tabs of the project around it, and the standalone mode of the
// SDK (scripts/service-dev.sh run) inside its visual double or in a plain page.
import { defineComponent } from "@queve/ui-kit/component";
import { HelloPage } from "./HelloPage";

defineComponent("queve-hello", [], (context) => <HelloPage context={context} />);
