// Generated from services/media/openapi.yaml by node scripts/openapi-types.mjs .: change that one, and run it.
export interface paths {
    "/media/{kind}": {
        get: operations["getMediaService"];
        post: operations["makeMedia"];
    };
    "/media/result/{token}": {
        get: operations["getMediaResult"];
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        Amount: string;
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
        Job: {
            id: string;
            /** @constant */
            object: "job";
            type: string;
            title?: string;
            /** @enum {string} */
            status: "splitting" | "queued" | "running" | "merging" | "completed" | "failed" | "cancelling" | "cancelled" | "expired";
            status_label?: string;
            url?: string;
            links?: {
                result?: string;
            };
            project: string;
            created_at: number;
            started_at: number | null;
            finished_at: number | null;
            estimated_end: number | null;
            deadline?: number | null;
            deadline_at_risk?: boolean;
            /** @enum {string} */
            priority: "high" | "medium" | "low" | "very_low";
            expires_at: number | null;
            progress: {
                parts_total: number;
                parts_done: number;
                percent: number;
            };
            estimated_cost: components["schemas"]["Amount"];
            cost: components["schemas"]["Amount"];
            params: Record<string, unknown>;
            results: string[];
            error: string | null;
            error_code?: string | null;
            local_data?: components["schemas"]["JobLocalData"];
            details: Record<string, unknown>;
            subject?: string | null;
            /** @enum {string} */
            via?: "key" | "context";
            metadata?: Record<string, unknown>;
        };
        JobLocalData: {
            runner: string;
            output: string | null;
            results: string[];
            files: {
                ref: string;
                sha256: string | null;
            }[];
        } | null;
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    getMediaService: {
        responses: {
            200: {
                content: {
                    "application/json": {
                        kind: string;
                        title: string;
                        help: string;
                        notice: string;
                        job_type: string;
                        batch: {
                            endpoint: string;
                            model: string;
                        } | null;
                        call: {
                            path: string;
                            model: string;
                            max: number;
                            wait: number;
                        } | null;
                        now: {
                            unit_cost: number;
                            max: number;
                            refusal: string;
                        } | null;
                        waits: string;
                        later: boolean;
                        deferred_price: string;
                        remaining: number | null;
                        fields: components["schemas"]["FormField"][];
                    };
                };
            };
        };
    };
    makeMedia: {
        requestBody: {
            content: {
                "multipart/form-data": {
                    mode: "now" | "later";
                    file?: string;
                    file_id?: string;
                    visible_label?: string;
                } & {
                    [key: string]: unknown;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": {
                        results: {
                            kind: "image" | "audio";
                            url: string;
                        }[];
                        keep_minutes: number;
                    };
                };
            };
            201: {
                content: {
                    "application/json": components["schemas"]["Job"] & {
                        message: string;
                    };
                };
            };
        };
    };
    getMediaResult: {
        responses: {
            200: {
                content: {
                    "image/png": string;
                    "audio/mpeg": string;
                };
            };
        };
    };
}
