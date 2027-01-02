// Generated from config/api/queve-v1.yaml by node scripts/openapi-types.mjs .: change that one, and run it.
export interface paths {
    "/me/projects": {
        get: operations["listMyProjects"];
    };
    "/me/frame": {
        get: operations["getFrame"];
    };
    "/me/context-token": {
        post: operations["createContextToken"];
    };
    "/jobs": {
        get: operations["listJobs"];
        post: operations["createJob"];
    };
    "/jobs/{job_id}/start": {
        post: operations["startJob"];
    };
    "/jobs/{job_id}/discard": {
        post: operations["discardJob"];
    };
    "/jobs/{job_id}/parts": {
        get: operations["listJobParts"];
    };
    "/jobs/{job_id}/files": {
        get: operations["listJobFiles"];
    };
    "/jobs/{job_id}/files/{name}": {
        get: operations["getJobFile"];
        put: operations["putJobFile"];
    };
    "/jobs/estimate": {
        get: operations["estimateJob"];
    };
    "/jobs/{job_id}": {
        get: operations["getJob"];
    };
    "/jobs/{job_id}/cancel": {
        post: operations["cancelJob"];
    };
    "/jobs/{job_id}/result": {
        get: operations["getJobResult"];
    };
    "/jobs/{job_id}/response": {
        get: operations["getDeferredResponse"];
    };
    "/shell": {
        get: operations["getShell"];
    };
    "/admin/tokens": {
        get: operations["listManagementTokens"];
        post: operations["createManagementToken"];
    };
    "/projects": {
        get: operations["listProjects"];
        post: operations["createProject"];
    };
    "/projects/{project}": {
        get: operations["getProject"];
        delete: operations["deleteProject"];
        patch: operations["updateProject"];
    };
    "/projects/{project}/members": {
        get: operations["listMembers"];
        put: operations["syncMembers"];
        post: operations["addMembers"];
    };
    "/people": {
        get: operations["listPeople"];
    };
    "/people/{subject}/notices": {
        post: operations["noticePerson"];
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        Amount: string;
        AmountOrNull: string | null;
        Conditions: WithRequired<components["schemas"]["ConditionsPatch"], "services" | "member_creation" | "api" | "api_models" | "models" | "quota_week" | "quota_5h" | "priority" | "storage_mb" | "api_rpm" | "api_tpm">;
        ConditionsPatch: {
            services?: string[];
            member_creation?: string[];
            api?: string[];
            api_models?: string[];
            models?: string[];
            quota_week?: components["schemas"]["Credits"];
            quota_5h?: components["schemas"]["Credits"];
            renews?: {
                weekday?: number;
                time?: string | null;
            };
            /** @enum {string} */
            priority?: "high" | "medium" | "low";
            storage_mb?: number | null;
            api_rpm?: number | null;
            api_tpm?: number | null;
        };
        ContextToken: {
            token: string;
            /** @enum {string} */
            token_type: "Bearer";
            expires_in: number;
            /** Format: date-time */
            expires_at: string;
        };
        ConversionEstimate: {
            /** @constant */
            type: "conversion";
            pages: number;
            /** @enum {string} */
            reading: "fast" | "full";
            /** @enum {string} */
            figures: "none" | "describe";
            estimated_cost: components["schemas"]["Amount"];
        };
        Credits: string | null;
        DocumentsEstimate: {
            /** @constant */
            object: "documents.estimate";
            files: number;
            new: number;
            pages: number;
            pages_full?: number;
            options?: {
                [key: string]: unknown;
            };
            references_available?: boolean;
            estimated_cost: components["schemas"]["Amount"];
            estimated_cost_now: components["schemas"]["AmountOrNull"];
            space?: {
                used_mb: number;
                needed_mb: number;
                limit_mb: number;
                fits: boolean;
            };
            documents: Record<string, unknown>[];
            remaining?: number | null;
        };
        Effective: {
            services: string[];
            api: string[];
            members_create: string[];
            chat_models: string[];
            refusals: {
                [key: string]: string;
            };
            creation_refusals: {
                [key: string]: string;
            };
        };
        Error: {
            error: {
                message: string;
                type: string;
                param?: string | null;
                code: string | null;
                fields?: {
                    [key: string]: {
                        [key: string]: string[];
                    };
                };
                rejected?: components["schemas"]["Rejected"][];
                project?: components["schemas"]["Project"];
                reasons?: string[];
                projects?: {
                    id: string;
                    name: string;
                    old: string;
                    new: string;
                }[];
                request_id?: string;
            };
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
        Frame: {
            service: {
                name: string;
                tagline: string;
                release: string | null;
            };
            person: {
                name: string;
                initials: string;
                staff: boolean;
                reader: boolean;
                logout: string;
            };
            menu: components["schemas"]["FrameLink"][];
            notices: string[];
            incidents?: {
                report: string | null;
                mine: string | null;
                tray: string | null;
            } | null;
            messages: {
                /** @enum {string} */
                kind: "success" | "info" | "warning" | "error";
                text: string;
            }[];
        };
        FrameLink: {
            url: string;
            label: string;
            icon?: string;
            id?: string;
            badge: number;
            badge_label: string;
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
        JobCreate: {
            type: string;
            params?: Record<string, unknown>;
            webhook?: string;
            deadline?: string | number;
            file_id?: string | string[];
            language?: string;
            text?: string;
            voice?: string;
            /** @default false */
            visible_label?: boolean | string;
            format?: string;
            prompt?: string;
            model?: string;
            narration?: string;
            music?: boolean | string;
            music_style?: string;
            image_consent?: boolean | string;
            style?: string;
            lyrics?: string;
            seconds?: number | string;
            seed?: number | string | null;
            estimate_only?: boolean | string;
            documents?: string;
            batch?: string;
            /** @enum {string} */
            mode?: "rebuild" | "repeat" | "ai";
            /** @enum {string} */
            reading?: "auto" | "full" | "fast";
            /** @enum {string} */
            figures?: "none" | "extract" | "describe";
            pages?: string;
            elements?: boolean | string;
            summary?: boolean | string;
            card?: boolean | string;
            references?: boolean | string;
            /** @enum {string} */
            doi?: "none" | "documents" | "all";
            formats?: string | ("docx" | "tex")[];
            keep?: boolean | string;
            originals?: boolean | string;
            now?: boolean | string;
        };
        JobCreateForm: components["schemas"]["JobCreate"] & {
            file?: string[];
            /** Format: binary */
            image?: string;
        };
        JobEstimate: {
            /** @constant */
            object: "job.estimate";
            type: string;
            estimated_cost: string | null;
            estimated_end: number | null;
            parts: number;
        };
        JobList: {
            /** @constant */
            object: "list";
            data: components["schemas"]["Job"][];
            has_more: boolean;
            first_id: string | null;
            last_id: string | null;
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
        JobPart: {
            id: string;
            seq: number;
            kind: string;
            resource: string;
            status: string;
            params: Record<string, unknown>;
            units: number;
            input: string;
            output: string;
            usage: Record<string, unknown>;
            error: string;
        };
        JobPartSpec: {
            kind: string;
            resource: string;
            params?: Record<string, unknown>;
            input?: Record<string, unknown>;
            input_path?: string;
            units?: number | {
                input_tokens?: number;
                output_tokens?: number;
                seconds?: number;
                characters?: number;
                images?: number;
                pages?: number;
            };
        };
        JobServiceCreate: {
            type: string;
            title?: string;
            params?: Record<string, unknown>;
            metadata?: Record<string, unknown>;
            parts?: components["schemas"]["JobPartSpec"][];
            split?: components["schemas"]["JobPartSpec"];
            estimate?: {
                kind?: string;
                resource: string;
                units?: unknown;
                params?: Record<string, unknown>;
            }[];
            inputs?: Record<string, unknown>;
            hold?: boolean;
            immediate?: boolean;
            now?: boolean;
            /** @default true */
            allow_very_low?: boolean;
            models?: string[];
            on_behalf?: {
                project: string;
                subject: string;
            };
        };
        JobServiceStart: {
            params?: Record<string, unknown>;
            metadata?: Record<string, unknown>;
            parts?: components["schemas"]["JobPartSpec"][];
        };
        Join: WithRequired<components["schemas"]["JoinPatch"], "open" | "auto">;
        JoinPatch: {
            open?: boolean;
            auto?: boolean;
        };
        ManagementToken: {
            id: number;
            name: string;
            /** @enum {string} */
            kind: "admin" | "project";
            project: {
                id: string;
                name: string;
            } | null;
            origin: string;
            own_origin_only: boolean;
            scopes: string[];
            hint: string;
            /** Format: date-time */
            created_at: string;
            created_by: string | null;
            /** Format: date-time */
            expires_at: string;
            /** Format: date-time */
            last_used_at: string | null;
            last_used_ip: string | null;
            /** Format: date-time */
            revoked_at: string | null;
            valid: boolean;
        };
        Member: {
            id: number;
            email: string;
            subject?: string | null;
            name: string;
            /** @enum {string} */
            role: "owner" | "member";
            /** @enum {string} */
            status: "pending" | "active" | "suspended";
            limit_week: components["schemas"]["Credits"];
            limit_5h: components["schemas"]["Credits"];
            source: string;
            active_keys: number;
            /** Format: date-time */
            created_at: string;
        };
        MemberList: {
            /** @constant */
            object?: "list";
            data: components["schemas"]["Member"][];
            has_more: boolean;
            next_cursor: string | null;
        };
        MembersAdd: {
            emails: string[];
            /**
             * @default member
             * @enum {string}
             */
            role?: "owner" | "member";
            /** @default true */
            notify?: boolean;
        };
        MembersAdded: {
            added: string[];
            pending: string[];
            existing: string[];
            rejected: components["schemas"]["Rejected"][];
        };
        MembersSync: {
            members: string[];
            owners?: string[];
            /** @default true */
            notify?: boolean;
        };
        Offer: WithRequired<components["schemas"]["OfferPatch"], "services" | "member_creation" | "api" | "api_models" | "models">;
        OfferPatch: {
            services?: string[];
            member_creation?: string[];
            api?: string[];
            api_models?: string[];
            models?: string[];
        };
        Person: {
            subject: string;
            name: string;
            email: string;
            is_staff: boolean;
            is_active: boolean;
        };
        Project: {
            id: string;
            url: string;
            name: string;
            summary: string;
            description?: string;
            /** @enum {string} */
            status: "requested" | "active" | "closed" | "deleted";
            personal: boolean;
            address?: string | null;
            /** Format: date */
            ends_on?: string | null;
            in_force: boolean;
            is_deleting: boolean;
            origin?: string;
            external_id?: string;
            conditions: components["schemas"]["Conditions"];
            offer: components["schemas"]["Offer"];
            sharing: components["schemas"]["Sharing"];
            join: components["schemas"]["Join"];
            effective: components["schemas"]["Effective"];
            tags?: components["schemas"]["Tags"];
            members: {
                active: number;
                pending: number;
                owners: string[];
            };
            sync: {
                /** @enum {string} */
                state: "pending" | "ok" | "error";
                error?: string;
            };
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            closed_at?: string | null;
            /** Format: date-time */
            deleted_at?: string | null;
            unused?: string[];
        };
        ProjectCreate: {
            name: string;
            summary: string;
            description?: string;
            /** Format: date */
            ends_on?: string | null;
            external_id?: string;
            owners: string[];
            members?: string[];
            conditions?: components["schemas"]["ConditionsPatch"];
            tags?: components["schemas"]["Tags"];
            /** @default true */
            notify?: boolean;
        };
        ProjectForMember: {
            id: string;
            url: string;
            name: string;
            summary: string;
            description: string;
            /** @enum {string} */
            status: "requested" | "active" | "closed" | "deleted";
            personal: boolean;
            address: string | null;
            /** Format: date */
            ends_on: string | null;
            in_force: boolean;
            is_deleting: boolean;
            effective: components["schemas"]["Effective"];
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            closed_at: string | null;
            /** Format: date-time */
            deleted_at: string | null;
        };
        ProjectHead: {
            project: {
                id: string;
                name: string;
                summary: string;
                address: string | null;
                /** @enum {string} */
                status: "requested" | "active" | "closed" | "deleted";
                status_label: string;
                color: string;
            };
            role: string;
            tabs: components["schemas"]["FrameLink"][];
        };
        ProjectList: {
            /** @constant */
            object?: "list";
            data: components["schemas"]["Project"][];
            has_more: boolean;
            next_cursor: string | null;
            total?: number;
        };
        ProjectPatch: {
            name?: string;
            summary?: string;
            description?: string;
            /** Format: date */
            ends_on?: string | null;
            conditions?: components["schemas"]["ConditionsPatch"];
            offer?: components["schemas"]["OfferPatch"];
            sharing?: components["schemas"]["SharingPatch"];
            join?: components["schemas"]["JoinPatch"];
            tags?: components["schemas"]["Tags"];
        };
        Rejected: {
            email: string;
            /** @enum {string} */
            reason: "invalid_email" | "domain_not_allowed";
        };
        Sharing: WithRequired<components["schemas"]["SharingPatch"], "margin" | "member_limit_week" | "member_limit_5h">;
        SharingPatch: {
            margin?: components["schemas"]["Credits"];
            member_limit_week?: components["schemas"]["Credits"];
            member_limit_5h?: components["schemas"]["Credits"];
        };
        SyncResult: {
            added: string[];
            removed: string[];
            role_changed: {
                email: string;
                /** @enum {string} */
                role: "owner" | "member";
            }[];
            unchanged: number;
            rejected: components["schemas"]["Rejected"][];
            kept: {
                email: string;
                /** @constant */
                reason: "last_owner";
            }[];
            dry_run: boolean;
        };
        Tags: {
            [key: string]: string;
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
    listMyProjects: {
        responses: {
            200: {
                content: {
                    "application/json": {
                        data: {
                            project: {
                                id: string;
                                name: string;
                                address: string;
                                status: "active" | "closed";
                            };
                            role: "owner" | "member";
                        }[];
                    };
                };
            };
        };
    };
    getFrame: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Frame"];
                };
            };
        };
    };
    createContextToken: {
        requestBody: {
            content: {
                "application/json": {
                    project?: string;
                    grant?: string;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["ContextToken"];
                };
            };
        };
    };
    listJobs: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["JobList"];
                };
            };
        };
    };
    createJob: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["JobCreate"] | components["schemas"]["JobServiceCreate"];
                "multipart/form-data": components["schemas"]["JobCreateForm"] | ({
                    job: string;
                } & {
                    [key: string]: string;
                });
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["DocumentsEstimate"] | components["schemas"]["ConversionEstimate"] | components["schemas"]["JobEstimate"] | components["schemas"]["Job"];
                };
            };
            201: {
                content: {
                    "application/json": components["schemas"]["Job"] & {
                        message?: string;
                        webhook?: {
                            url: string;
                            secret: string;
                        };
                    };
                };
            };
        };
    };
    startJob: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["JobServiceStart"];
                "multipart/form-data": {
                    job: string;
                } & {
                    [key: string]: string;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Job"];
                };
            };
        };
    };
    discardJob: {
        responses: {
            204: {
            };
        };
    };
    listJobParts: {
        responses: {
            200: {
                content: {
                    "application/json": {
                        data: components["schemas"]["JobPart"][];
                    };
                };
            };
        };
    };
    listJobFiles: {
        responses: {
            200: {
                content: {
                    "application/json": {
                        data: string[];
                    };
                };
            };
        };
    };
    getJobFile: {
        responses: {
            200: {
                content: {
                    "application/octet-stream": string;
                };
            };
            206: {
                content: {
                    "application/octet-stream": string;
                };
            };
        };
    };
    putJobFile: {
        requestBody: {
            content: {
                "application/octet-stream": string;
            };
        };
        responses: {
            204: {
            };
        };
    };
    estimateJob: {
        responses: {
            200: {
                content: {
                    "application/json": {
                        type: string;
                        estimated_cost: components["schemas"]["Amount"] | null;
                        cost_text: string | null;
                        share: string;
                        estimated_end: number | null;
                        end: string;
                        late: boolean;
                        notice: string;
                    };
                };
            };
        };
    };
    getJob: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Job"];
                };
            };
        };
    };
    cancelJob: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Job"];
                };
            };
        };
    };
    getJobResult: {
        responses: {
            200: {
                content: {
                    "text/plain": string;
                    "application/x-subrip": string;
                    "text/vtt": string;
                    "application/json": Record<string, unknown>;
                    "audio/mpeg": string;
                    "audio/ogg": string;
                    "audio/wav": string;
                    "application/zip": string;
                    "video/mp4": string;
                    "image/jpeg": string;
                    "application/octet-stream": string;
                };
            };
            206: {
                content: {
                    "application/octet-stream": string;
                };
            };
        };
    };
    getDeferredResponse: {
        responses: {
            200: {
                headers: {
                    "Queve-Job"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": Record<string, unknown>;
                    "audio/mpeg": string;
                    "application/octet-stream": string;
                };
            };
            206: {
                content: {
                    "application/octet-stream": string;
                };
            };
        };
    };
    getShell: {
        responses: {
            200: {
                content: {
                    "application/json": {
                        notices: string[];
                        report_url: string | null;
                        browser_errors: Record<string, unknown> | null;
                        pages: {
                            service: string;
                            path: string;
                            title: string;
                            element: string;
                            script: string;
                            styles: string[];
                            tab?: string;
                            attributes?: {
                                [key: string]: string;
                            };
                            frame?: "bar";
                            help?: string;
                            development?: boolean;
                        }[];
                    };
                };
            };
        };
    };
    listManagementTokens: {
        responses: {
            200: {
                content: {
                    "application/json": {
                        tokens: components["schemas"]["ManagementToken"][];
                        has_more: boolean;
                        next_cursor: string | null;
                        scopes: {
                            [key: string]: string;
                        };
                    };
                };
            };
        };
    };
    createManagementToken: {
        requestBody: {
            content: {
                "application/json": {
                    name: string;
                    scopes: string[];
                    origin?: string;
                    own_origin_only?: boolean;
                    expires: string;
                };
            };
        };
        responses: {
            201: {
                content: {
                    "application/json": {
                        token: string;
                        item: components["schemas"]["ManagementToken"];
                        example: string;
                    };
                };
            };
        };
    };
    listProjects: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["ProjectList"];
                };
            };
        };
    };
    createProject: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProjectCreate"];
            };
        };
        responses: {
            201: {
                headers: {
                    Location?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Project"];
                };
            };
        };
    };
    getProject: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Project"] | components["schemas"]["ProjectForMember"];
                };
            };
        };
    };
    deleteProject: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Project"];
                };
            };
        };
    };
    updateProject: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProjectPatch"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Project"];
                };
            };
        };
    };
    listMembers: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["MemberList"];
                };
            };
        };
    };
    syncMembers: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["MembersSync"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["SyncResult"];
                };
            };
        };
    };
    addMembers: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["MembersAdd"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["MembersAdded"];
                };
            };
        };
    };
    listPeople: {
        responses: {
            200: {
                content: {
                    "application/json": {
                        data: components["schemas"]["Person"][];
                    };
                };
            };
        };
    };
    noticePerson: {
        requestBody: {
            content: {
                "application/json": {
                    message: string;
                };
            };
        };
        responses: {
            201: {
            };
        };
    };
}
type WithRequired<T, K extends keyof T> = T & {
    [P in K]-?: T[P];
};
