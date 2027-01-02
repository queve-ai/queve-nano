// The pages of the services of media in each project (<queve-media kind="images">), the script of its [[page]]
// (queve-service.toml): the shell of queve mounts the element at their addresses, with the header and the tabs of the
// project around it, and the standalone mode of the SDK (scripts/service-dev.sh run) inside its visual double.
import { defineComponent } from "@queve/ui-kit/component";
import { MediaPage } from "./MediaPage";

defineComponent("queve-media", ["kind"], (context, { kind }) => <MediaPage context={context} kind={kind} />);
