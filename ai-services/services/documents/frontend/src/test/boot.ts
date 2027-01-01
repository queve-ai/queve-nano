// A bootstrap object for the tests of the components.
import type { Boot } from "../app/boot";

export function makeBoot(overrides: Partial<Boot> = {}, assistant: Partial<NonNullable<Boot["assistant"]>> = {}): Boot {
  const project = { address: "fisica", name: "Física I", url: "/p/fisica/" };
  return {
    mode: "page",
    csrf: "token",
    base: "/p/fisica/experts/a1b2c3d4e5/",
    project,
    assistant: {
      id: "a1b2c3d4e5",
      name: "Normativa",
      description: "Las normas de la escuela",
      project,
      template: "study",
      norms: false,
      hasDocuments: true,
      answers: assistant.hasDocuments ?? true,
      otherExperts: 0,
      chatOpen: true,
      personal: false,
      contact: "la Secretaría",
      allowDownload: true,
      conversationDays: 90,
      ...assistant,
    },
    viewer: { anonymous: false, member: true, manage: false, staff: false, restrictedHidden: false, loginUrl: "/login/", name: "Ana" },
    features: { documents_public: true },
    chatUrl: "/p/fisica/chat/",
    brand: { name: "queve", logo: "/branding/logo.svg", icon: "/branding/icon.svg" },
    page: "assistant",
    ...overrides,
  };
}
