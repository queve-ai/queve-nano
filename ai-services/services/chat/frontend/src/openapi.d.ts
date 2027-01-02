// Generated from services/chat/openapi.yaml by node scripts/openapi-types.mjs .: change that one, and run it.
export interface paths {
    "/projects/{project}/chat": {
        get: operations["getProjectChat"];
    };
    "/projects/{project}/chat/ready": {
        post: operations["projectChatReady"];
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: never;
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    getProjectChat: {
        responses: {
            200: {
                content: {
                    "application/json": {
                        project: {
                            id: string;
                            address: string | null;
                            name: string;
                        };
                        app: string;
                        page: string;
                        ready: string;
                        skills: {
                            name: string;
                            title: string;
                            description: string;
                        }[];
                        connectors: {
                            name: string;
                            description: string;
                            domain: string;
                        }[];
                        carries: string;
                    };
                };
            };
        };
    };
    projectChatReady: {
        responses: {
            200: {
                content: {
                    "application/json": {
                        ready: boolean;
                    };
                };
            };
        };
    };
}
