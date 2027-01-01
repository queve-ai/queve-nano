// Generated from services/agentplugins/openapi.yaml by node scripts/openapi-types.mjs .: change that one, and run it.
export interface paths {
    "/projects/{project}/skills": {
        get: operations["listSkills"];
        post: operations["createSkill"];
    };
    "/projects/{project}/skills/platform": {
        put: operations["chooseSkillsPlatform"];
    };
    "/projects/{project}/skills/{name}": {
        get: operations["getSkill"];
        delete: operations["deleteSkill"];
        patch: operations["updateSkill"];
    };
    "/projects/{project}/connectors": {
        get: operations["listConnectors"];
        post: operations["createConnector"];
    };
    "/projects/{project}/connectors/{connector_id}": {
        get: operations["getConnector"];
        delete: operations["deleteConnector"];
        patch: operations["updateConnector"];
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        Connector: {
            id: number;
            name: string;
            /** @description Its short name, unique in the project: with it, it is turned on in the chat of the project by API (+mcp:<short name>). */
            slug: string;
            description: string;
            /** @description Its address, only for who manages the project: it may carry a secret of the service. */
            url?: string;
            domain?: string;
            /** @enum {string} */
            auth: "none" | "key";
            /** @description Whether it has a shared key; the key is never returned. */
            has_key: boolean;
            /** Format: date-time */
            created_at?: string;
            /** Format: date-time */
            updated_at?: string;
            /** @description With `?describe=true`, for who manages the project: the fields of its form, with their values (the key, never). */
            form?: components["schemas"]["FormField"][];
        };
        ConnectorList: {
            offered: boolean;
            /** @description Why it does not offer them (empty if it does). */
            not_offered: string;
            domains: string[];
            connectors: components["schemas"]["Connector"][];
            /** @description Whether the caller manages the project (adds, changes and deletes them). */
            manage: boolean;
            max_connectors: number;
            /** @description Whether the project is open (closed, they are not changed). */
            open: boolean;
            /** @description With `?describe=true`, for who manages the project: the fields of the form of a new MCP server. */
            form?: components["schemas"]["FormField"][];
        };
        ConnectorSaved: components["schemas"]["Connector"];
        ConnectorWrite: {
            name?: string;
            /** @description Empty when creating it: it is proposed from the name. */
            slug?: string;
            description?: string;
            /** @description https://, of an allowed domain. */
            url?: string;
            /** @enum {string} */
            auth?: "none" | "key";
            /** @description With auth key; empty when changing, the one that it had stays. */
            key?: string;
        };
        FormField: {
            name: string;
            /** @enum {string} */
            type: "text" | "textarea" | "select" | "radio" | "checkbox" | "datetime" | "date" | "url" | "number" | "file" | "password";
            label: string;
            help: string;
            required: boolean;
            disabled: boolean;
            value: string | number | boolean;
            choices: string[][] | null;
            maxLength: number | null;
            attrs?: {
                rows?: number;
                min?: number;
                max?: number;
                accept?: string;
            };
        };
        PlatformSkill: {
            name: string;
            title: string;
            description?: string;
            on: boolean;
        };
        Skill: {
            /** @description Short and without spaces; it is the one written in the chat with $. */
            name: string;
            title: string;
            /** @description What it is for and when to use it; the model reads it too. */
            description: string;
            /** @description Only for who manages the project: a member sees what it is for and how to ask for it. */
            instructions?: string;
            only_when_asked: boolean;
            /** Format: date-time */
            created_at?: string;
            /** Format: date-time */
            updated_at?: string;
            /** @description With `?describe=true`, for who manages the project: the fields of its form, with their values. */
            form?: components["schemas"]["FormField"][];
        };
        SkillList: {
            /** @description Whether the project offers the skills to its members. */
            offered: boolean;
            /** @description Why it does not offer them (empty if it does). */
            not_offered: string;
            platform: components["schemas"]["PlatformSkill"][];
            skills: components["schemas"]["Skill"][];
            /** @description Those that its members can use in the chat of the project, those of the platform first. */
            available: {
                name: string;
                title: string;
                description: string;
                platform: boolean;
                only_when_asked: boolean;
            }[];
            /** @description Whether the caller manages the project (creates them and chooses those of the platform). */
            manage: boolean;
            /** @description How many of its own the project can have. */
            max_skills: number;
            /** @description Whether its members also create their own in the chat. */
            members_create: boolean;
            /** @description Whether the project is open (closed, they are not changed). */
            open: boolean;
            /** @description With `?describe=true`, for who manages the project: the fields of the form of a new skill. */
            form?: components["schemas"]["FormField"][];
        };
        SkillSaved: components["schemas"]["Skill"];
        SkillWrite: {
            name?: string;
            title?: string;
            description?: string;
            instructions?: string;
            only_when_asked?: boolean;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    listSkills: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["SkillList"];
                };
            };
        };
    };
    createSkill: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillWrite"];
            };
        };
        responses: {
            201: {
                content: {
                    "application/json": components["schemas"]["SkillSaved"];
                };
            };
        };
    };
    chooseSkillsPlatform: {
        requestBody: {
            content: {
                "application/json": {
                    on: string[];
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": {
                        platform: components["schemas"]["PlatformSkill"][];
                    };
                };
            };
        };
    };
    getSkill: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Skill"];
                };
            };
        };
    };
    deleteSkill: {
        responses: {
            204: {
            };
        };
    };
    updateSkill: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["SkillWrite"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["SkillSaved"];
                };
            };
        };
    };
    listConnectors: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["ConnectorList"];
                };
            };
        };
    };
    createConnector: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConnectorWrite"];
            };
        };
        responses: {
            201: {
                content: {
                    "application/json": components["schemas"]["ConnectorSaved"];
                };
            };
        };
    };
    getConnector: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Connector"];
                };
            };
        };
    };
    deleteConnector: {
        responses: {
            204: {
            };
        };
    };
    updateConnector: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConnectorWrite"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["ConnectorSaved"];
                };
            };
        };
    };
}
