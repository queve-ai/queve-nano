// What a person reads in the frame of the services on another platform, all of it here, in English; each other language is a catalogue of
// locale/. What the server says is in platform-adapter/container/services_container/texts.py.
import { addTexts, language, t } from "@queve/ui-kit/texts";
import es from "./locale/es.json";

addTexts("es", es);

export const texts = {
  get platformProject() { return t("Keys and people"); },
  get lightTheme() { return t("Use the light theme"); },
  get darkTheme() { return t("Use the dark theme"); },
  undefinedElement: (name: string) => t("The service does not define «{0}».", name),
  notOpened: (reason: string) => t("This page could not be opened: {0}", reason),
  get main() { return t("Main"); },
  get here() { return t("You are at"); },
  get language() { return t("Language"); },
  get skip() { return t("Skip to the content"); },
  home: (title: string) => t("{0}: home", title),
  get loading() { return t("Loading…"); },
  get retry() { return t("Try again"); },
  get notFound() { return t("Not found"); },
  get notFoundText() { return t("This page does not exist, or it belongs to a project that you do not have here."); },
  get leave() { return t("Sign out"); },
  get ended() { return t("Your session has ended. Copy what you want to keep from this page and sign in again."); },
  noProject: {
    get title() { return t("You cannot use this project"); },
    get text() { return t("You are not in it, or it no longer exists. Ask one of its owners to add you."); },
    get fixed() {
      return t("This page can only be used with one project, and you are not in it, or it no longer exists. No other has been used. Ask one of its owners to add you, or tell whoever gave you this page.");
    },
  },
  signIn: {
    get title() { return t("Sign in"); },
    get keycloak() { return t("Use your account of the organization."); },
    get password() { return t("Password"); },
    get passwordHelp() { return t("The one set by whoever installed this service."); },
    get failed() { return t("You could not be signed in. Try again."); },
    get button() { return t("Sign in"); },
  },
  get payer() { return t("Project that pays"); },
  pays: (project: string) => t("Pays: {0}", project),
  left: (left: number, limit: number, reset: string | null, whose?: "person" | "project") => {
    const number = (n: number) => n.toLocaleString(language(), { maximumFractionDigits: 2 });
    const [rest, most] = [number(Math.max(left, 0)), number(limit)];
    const day = reset && new Date(reset).toLocaleDateString(language(), { day: "numeric", month: "long" });
    if (whose === "person") return day ? t("You have {0} of your {1} credits left until {2}", rest, most, day) : t("You have {0} of your {1} credits left", rest, most);
    if (whose === "project") return day ? t("The project has {0} of {1} credits left, for everybody, until {2}", rest, most, day)
      : t("The project has {0} of {1} credits left, for everybody", rest, most);
    return day ? t("{0} of {1} credits left until {2}", rest, most, day)
      : t("{0} of {1} credits left", rest, most);
  },
  projects: {
    get title() { return t("Your projects"); },
    get lead() { return t("The project that you choose pays for what you use in the services."); },
    get personal() { return t("Personal"); },
    get shared() { return t("Shared"); },
    get open() { return t("See its services"); },
    get remove() { return t("Remove"); },
    removeLabel: (name: string) => t("Remove the key of {0}", name),
    removed: (name: string) => t("The key of «{0}» has been removed. It is still valid in the platform: if you no longer want it, revoke it there.", name),
    gone: (name: string) => t("The key of «{0}» is no longer valid. To go on using that project, create another and paste it.", name),
    get none() { return t("You have not added any yet."); },
    get noneThere() { return t("You have no project to pay with here. Ask whoever runs the platform for access to one."); },
  },
  key: {
    get title() { return t("Add a project"); },
    get lead() { return t("Create a key in the project that is going to pay and paste it here, only once. It is kept encrypted and is not shown again."); },
    get where() { return t("Create a key"); },
    get label() { return t("Key of the project"); },
    get button() { return t("Add"); },
    added: (name: string) => t("«{0}» has been added.", name),
  },
  jobs: {
    get title() { return t("Jobs"); },
    get one() { return t("Job"); },
    get lead() { return t("What you have ordered in the services of this project. You can leave: they go on."); },
    get none() { return t("You have not ordered any yet."); },
    get team() { return t("Of the team"); },
    get teamLead() { return t("What the other owners and editors of the project have made. You can see it and download it."); },
    get teamNone() { return t("The others have not made anything yet."); },
    get teamSees() { return t("What you make here is also seen by the other owners and editors of the project, in «Jobs»."); },
    get by() { return t("Ordered by"); },
    get more() { return t("See more"); },
    get type() { return t("Type"); },
    get status() { return t("Status"); },
    get progress() { return t("Progress"); },
    percent: (percent: number) => t("{0}%", percent),
    get ordered() { return t("Ordered"); },
    get finished() { return t("Finished"); },
    get result() { return t("Result"); },
    until: (date: string) => t("Available until {0}.", date),
    get expired() { return t("The result has expired and has been deleted."); },
    image: (n: number, count: number) => t("Image {0} of {1}", n, count),
    get save() { return t("Download"); },
    saveImage: (n: number) => t("Download image {0}", n),
    get delete() { return t("Delete the job"); },
    get deleteAsk() { return t("The job and what it has made are deleted, and cannot be recovered. Do you want to delete it?"); },
    get cancel() { return t("Cancel the job"); },
    get cancelHelp() { return t("If you cancel it, nothing else is asked of the models. What has already been asked is paid all the same."); },
    get cancelled() { return t("It has been cancelled."); },
    get goOn() { return t("Go on with the job"); },
    goOnHelp: (date: string) => t("What was already done is kept until {0}. Until then it can go on from where it was, without paying for it again.", date),
    get goingOn() { return t("The job goes on from where it was."); },
  },
  services: {
    get title() { return t("AI services"); },
    get open() { return t("Open"); },
    get onlyApi() { return t("Only by API"); },
    get worse() { return t("It works worse than it should:"); },
    get worseWho() { return t("Only the owners and the editors of the project read this. An administrator of the platform can solve it."); },
  },
};
