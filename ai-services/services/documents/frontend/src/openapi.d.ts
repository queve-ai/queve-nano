// Generated from services/documents/openapi.yaml by node scripts/openapi-types.mjs .: change that one, and run it.
export interface paths {
    "/batches/estimate": {
        post: operations["estimateDocumentsBatch"];
    };
    "/batches/{job_id}/documents": {
        get: operations["listBatchDocuments"];
    };
    "/batches/{job_id}/documents/{n}/result": {
        get: operations["getBatchDocumentResult"];
    };
    "/admin/experts": {
        get: operations["listAllExperts"];
    };
    "/experts": {
        get: operations["listExperts"];
    };
    "/experts/{expert}": {
        get: operations["getExpert"];
        delete: operations["deleteExpert"];
        patch: operations["updateExpert"];
    };
    "/experts/{expert}/documents": {
        get: operations["listExpertDocuments"];
        post: operations["addExpertDocuments"];
    };
    "/experts/{expert}/documents/batch": {
        post: operations["batchExpertDocuments"];
    };
    "/experts/{expert}/documents/order": {
        put: operations["orderExpertDocuments"];
    };
    "/experts/{expert}/documents/copy": {
        post: operations["copyExpertDocuments"];
    };
    "/experts/{expert}/documents/{document}": {
        get: operations["getExpertDocument"];
        delete: operations["removeExpertDocument"];
        patch: operations["updateExpertDocument"];
    };
    "/experts/{expert}/documents/{document}/pdf": {
        get: operations["getExpertDocumentPdf"];
    };
    "/experts/{expert}/documents/{document}/original": {
        get: operations["getExpertDocumentOriginal"];
    };
    "/experts/{expert}/documents/{document}/assets": {
        get: operations["getExpertDocumentAsset"];
    };
    "/experts/{expert}/documents/{document}/chunks/{chunk}": {
        get: operations["getExpertChunk"];
    };
    "/experts/{expert}/documents/{document}/elements/{element}": {
        get: operations["getExpertElement"];
    };
    "/experts/{expert}/documents/{document}/versions": {
        post: operations["addExpertDocumentVersion"];
    };
    "/experts/{expert}/documents/{document}/versions/{number}": {
        get: operations["getExpertDocumentVersion"];
        patch: operations["correctExpertDocumentVersion"];
    };
    "/experts/{expert}/documents/{document}/versions/{number}/preview": {
        post: operations["previewExpertDocumentVersion"];
    };
    "/experts/{expert}/documents/{document}/versions/{number}/publish": {
        post: operations["publishExpertDocumentVersion"];
    };
    "/experts/{expert}/documents/{document}/versions/{number}/assets": {
        get: operations["getExpertDocumentVersionAsset"];
    };
    "/experts/{expert}/documents/{document}/versions/{number}/original": {
        get: operations["getExpertDocumentVersionOriginal"];
    };
    "/experts/{expert}/documents/{document}/versions/{number}/pdf": {
        get: operations["getExpertDocumentVersionPdf"];
    };
    "/experts/{expert}/public": {
        post: operations["decideExpertPublic"];
    };
    "/experts/{expert}/search": {
        post: operations["searchExpert"];
    };
    "/experts/{expert}/repeals": {
        get: operations["listExpertRepeals"];
        post: operations["decideExpertRepeal"];
    };
    "/experts/{expert}/conversations": {
        get: operations["listExpertConversations"];
        delete: operations["deleteExpertConversations"];
    };
    "/experts/{expert}/conversations/{key}": {
        get: operations["getExpertConversation"];
        put: operations["saveExpertConversation"];
        delete: operations["deleteExpertConversation"];
    };
    "/experts/{expert}/ask": {
        post: operations["askExpert"];
    };
    "/collections/{collection}": {
        get: operations["getCollection"];
        delete: operations["deleteCollection"];
        patch: operations["updateCollection"];
    };
    "/collections/{collection}/app": {
        get: operations["getCollectionApp"];
    };
    "/collections/{collection}/documents": {
        get: operations["listCollectionDocuments"];
        post: operations["addCollectionDocuments"];
    };
    "/collections/{collection}/documents/batch": {
        post: operations["batchCollectionDocuments"];
    };
    "/collections/{collection}/documents/order": {
        put: operations["orderCollectionDocuments"];
    };
    "/collections/{collection}/documents/copy": {
        post: operations["copyCollectionDocuments"];
    };
    "/collections/{collection}/documents/{document}": {
        get: operations["getCollectionDocument"];
        delete: operations["removeCollectionDocument"];
        patch: operations["updateCollectionDocument"];
    };
    "/collections/{collection}/documents/{document}/pdf": {
        get: operations["getCollectionDocumentPdf"];
    };
    "/collections/{collection}/documents/{document}/original": {
        get: operations["getCollectionDocumentOriginal"];
    };
    "/collections/{collection}/documents/{document}/assets": {
        get: operations["getCollectionDocumentAsset"];
    };
    "/collections/{collection}/documents/{document}/chunks/{chunk}": {
        get: operations["getCollectionChunk"];
    };
    "/collections/{collection}/documents/{document}/elements/{element}": {
        get: operations["getCollectionElement"];
    };
    "/collections/{collection}/documents/{document}/versions": {
        post: operations["addCollectionDocumentVersion"];
    };
    "/collections/{collection}/documents/{document}/versions/{number}": {
        get: operations["getCollectionDocumentVersion"];
        patch: operations["correctCollectionDocumentVersion"];
    };
    "/collections/{collection}/documents/{document}/versions/{number}/preview": {
        post: operations["previewCollectionDocumentVersion"];
    };
    "/collections/{collection}/documents/{document}/versions/{number}/publish": {
        post: operations["publishCollectionDocumentVersion"];
    };
    "/collections/{collection}/documents/{document}/versions/{number}/original": {
        get: operations["getCollectionDocumentVersionOriginal"];
    };
    "/collections/{collection}/documents/{document}/versions/{number}/assets": {
        get: operations["getCollectionDocumentVersionAsset"];
    };
    "/collections/{collection}/documents/{document}/versions/{number}/pdf": {
        get: operations["getCollectionDocumentVersionPdf"];
    };
    "/collections/{collection}/search": {
        post: operations["searchCollection"];
    };
    "/collections/{collection}/ask": {
        post: operations["askCollection"];
    };
    "/projects/{project}/app": {
        get: operations["getProjectApp"];
    };
    "/projects/{project}/experts": {
        get: operations["listProjectExperts"];
        post: operations["createExpert"];
    };
    "/projects/{project}/experts/default": {
        put: operations["setDefaultExpert"];
    };
    "/projects/{project}/notebooks": {
        get: operations["listProjectNotebooks"];
        post: operations["createNotebook"];
    };
    "/notebooks/{notebook}": {
        get: operations["getNotebook"];
        delete: operations["deleteNotebook"];
        patch: operations["updateNotebook"];
    };
    "/notebooks/{notebook}/sharing": {
        get: operations["getNotebookSharing"];
        put: operations["shareNotebook"];
    };
    "/notebooks/{notebook}/conversations": {
        get: operations["listNotebookConversations"];
        delete: operations["deleteNotebookConversations"];
    };
    "/notebooks/{notebook}/conversations/{key}": {
        get: operations["getNotebookConversation"];
        put: operations["saveNotebookConversation"];
        delete: operations["deleteNotebookConversation"];
    };
    "/notebooks/{notebook}/notes": {
        get: operations["listNotebookNotes"];
        post: operations["createNotebookNote"];
    };
    "/notebooks/{notebook}/notes/{number}": {
        get: operations["getNotebookNote"];
        delete: operations["deleteNotebookNote"];
        patch: operations["updateNotebookNote"];
    };
    "/notebooks/{notebook}/notes/{number}/source": {
        post: operations["noteToSource"];
    };
    "/notebooks/{notebook}/materials": {
        get: operations["listNotebookMaterials"];
        post: operations["requestNotebookMaterial"];
    };
    "/notebooks/{notebook}/materials/{number}": {
        get: operations["getNotebookMaterial"];
        delete: operations["deleteNotebookMaterial"];
    };
    "/notebooks/{notebook}/materials/{number}/audio": {
        get: operations["getNotebookMaterialAudio"];
    };
    "/notebooks/{notebook}/materials/{number}/source": {
        post: operations["materialToSource"];
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        AdminExpert: {
            id: string;
            name: string;
            /** @description Its page in queve. */
            url: string;
            /** @description Its management page. */
            manage: string;
            project: {
                id: string;
                address: string | null;
                name: string;
                url: string;
            };
            personal: boolean;
            /** @description The email of who created a personal one (empty in one of the project). */
            author: string;
            documents: number;
            /** @description How many of its documents are published. */
            published: number;
            public: {
                /** @description Whether its documents are public by default. */
                wanted: boolean;
                approved: boolean;
            };
        };
        Amount: string;
        AmountOrNull: string | null;
        Answer: {
            /** @description In Markdown, with the citations [n]. */
            answer: string;
            /** @description Whether the documents had the answer (if not, «Not stated» and the most similar fragments). */
            found: boolean;
            sources: components["schemas"]["Source"][];
            /** @description The query used to search (the question, rewritten with the history). */
            query: string;
            reranked: boolean;
            usage: {
                input_tokens?: number;
                output_tokens?: number;
            } | null;
        };
        /** @description The start of the application of the experts, the notebooks and «My documents» (documents/app.py, boot). */
        AppBoot: {
            /** @enum {string} */
            mode: "page" | "embed";
            csrf?: string;
            base: string;
            page: string;
            collection: Record<string, unknown> | null;
            project: Record<string, unknown> | null;
            viewer: Record<string, unknown>;
            features: Record<string, unknown>;
            embed?: Record<string, unknown>;
        };
        BatchResult: {
            results: {
                id: number;
                ok: boolean;
                error?: string;
            }[];
        };
        /** @description A message as the application shows it. */
        ChatMessage: {
            id?: string;
            /** @enum {string} */
            role: "user" | "assistant";
            /** @enum {string} */
            kind?: "ask" | "search";
            text?: string;
            sources?: Record<string, unknown>[];
            status?: string;
            found?: boolean;
            error?: string;
        };
        Chunk: {
            id: number;
            document_id: number;
            anchor: string;
            page: number | null;
            text: string;
            boxes: number[][];
        };
        Conversation: {
            /** @description Its key. */
            id: string;
            title: string;
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            updated_at: string;
            api: string;
            messages?: components["schemas"]["ChatMessage"][];
        };
        ConversationList: {
            /** @constant */
            object: "list";
            data: components["schemas"]["Conversation"][];
        };
        ConversationWrite: {
            title?: string;
            messages: components["schemas"]["ChatMessage"][];
        };
        Document: {
            /** @description Its number, which names it in the routes. */
            id: number;
            /** @description Its address in queve. */
            slug: string;
            title: string;
            folder: string;
            /** @description Its page in the viewer of queve, if it is published. */
            url: string | null;
            api: string;
            published: boolean;
            kind: string | null;
            pages: number | null;
            in_force: boolean;
            public: boolean;
            /** @description The published version. */
            version: number | null;
            /** Format: date-time */
            published_at: string | null;
            downloadable: boolean;
            /** @description The route of its PDF of the viewer. */
            pdf: string | null;
            /** @description The route of its original. */
            original: string | null;
            /**
             * @description For who manages it: its own (null: that of the expert).
             * @enum {string|null}
             */
            visibility?: "public" | "restricted" | null;
            /** @enum {string} */
            effective_visibility?: "public" | "restricted";
            position?: number;
            last?: components["schemas"]["Version"] | null;
            html?: string;
            outline?: components["schemas"]["OutlineItem"][];
            official?: boolean;
            source?: {
                url: string;
                /** Format: date-time */
                fetched_at: string | null;
            } | null;
            norm?: {
                rank: string;
                body: string;
                /** Format: date */
                approved_on: string | null;
                published_in: string;
                modifies: string;
                repeals: string;
            } | null;
            settings?: components["schemas"]["DocumentSettings"];
            /** @description For who manages it, a document alone: what may be wrong in its conversion. */
            doubts?: {
                kind: string;
                reason: string;
                page: number | null;
                excerpt: string;
            }[];
            /** @description What the AI did with it, in a batch of the service «Documents». */
            ai?: {
                summary?: string;
                /** @description The card: each field, with its value and its page. */
                card?: {
                    [key: string]: {
                        valor?: string;
                        pagina?: number | null;
                    } & {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description The batch that it came from, or empty. */
            batch?: string;
            /** @description Only of a document of the team: the name of who uploaded it, or empty if it is not known. */
            uploaded_by?: string;
            /** @description Only of a document of the team: the name of who corrected its conversion the last, or empty. */
            corrected_by?: string;
            /** @description Its header and its references, if they were extracted. */
            bibliography?: {
                header?: components["schemas"]["Work"];
                references?: components["schemas"]["Work"][];
            };
            versions?: components["schemas"]["Version"][];
            forms?: {
                document?: components["schemas"]["FormField"][];
                version?: components["schemas"]["FormField"][];
            };
        };
        /** @description A web page that is imported (`url`), or a text that is pasted (`text`), which becomes a Markdown document. */
        DocumentImport: {
            /** Format: uri */
            url: string;
            title?: string;
        } | {
            text: string;
            title?: string;
        };
        DocumentList: {
            /** @constant */
            object: "list";
            data: components["schemas"]["Document"][];
            folders: string[];
            /** @description With `?experts=all`. */
            experts?: (components["schemas"]["Expert"] & {
                documents: components["schemas"]["Document"][];
            })[];
            forms?: {
                upload?: components["schemas"]["FormField"][];
                import?: components["schemas"]["FormField"][];
            };
        };
        /** @description The fields of the form of the document on the web. Those of the norm (`norm_*`, `in_force`), only in an expert of norms; the address (`slug`), only before publishing it. */
        DocumentSettings: {
            title?: string;
            slug?: string;
            folder?: string;
            /** @enum {string} */
            visibility?: "" | "public" | "restricted";
            position?: number;
            source_url?: string;
            in_force?: boolean;
            norm_rank?: string;
            norm_body?: string;
            /** @description YYYY-MM-DD, or empty */
            norm_approved_on?: string;
            norm_published_in?: string;
            norm_modifies?: string;
            norm_repeals?: string;
        };
        DocumentUpload: {
            /** @description One or several. */
            file?: string[];
            /** @description Files of yours of `/api/openai/v1/files`, instead of `file`. */
            file_id?: string[];
            /** @description Empty: the name of the file (with several, always). */
            title?: string;
            /** @description Its address; empty, it is proposed from the title. */
            slug?: string;
            folder?: string;
            /** @enum {string} */
            visibility?: "" | "public" | "restricted";
            /**
             * Format: binary
             * @description If the file is a PDF, its source format (Markdown, HTML or DOCX) to index it.
             */
            source?: string;
        };
        DocumentsAdded: {
            /** @constant */
            object: "list";
            data: components["schemas"]["Document"][];
        };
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
        Element: {
            /** @description Its reference: `texts-12`. */
            id: string;
            document_id: number;
            /** @description Its type, that of docling: `text`, `section_header`, `list_item`, `table`, `picture`… */
            label: string;
            /** @description The anchor of its section in the text of the viewer. */
            anchor: string;
            page: number | null;
            text: string;
            /** @description [[page, left, top, right, bottom]] as fractions of the page, or [[page]] if only the page is known. */
            boxes: number[][];
        };
        Expert: {
            /** @description Its identifier, which does not change. */
            id: string;
            /**
             * @description The kind of collection: `expert` through `experts/`; through `collections/`, also the notebooks of the caller.
             * @enum {string}
             */
            kind: "expert" | "notebook" | "my_documents" | "team_documents";
            name: string;
            description: string;
            project: {
                id: string;
                address: string;
                name: string;
            };
            /** @description Its page in queve. */
            url: string;
            /** @description Its route in this API, under `experts/` or `collections/`, like that of the request. */
            api: string;
            /** @enum {string} */
            template: "study" | "norms";
            norms: boolean;
            personal: boolean;
            has_documents: boolean;
            /** @description Whether it can be asked: it has documents, or answers only with its instructions. */
            answers: boolean;
            /** @description Whether it can be asked now (its dates). */
            chat_open: boolean;
            model: string;
            /** @description Who to ask if it is not stated. */
            contact: string;
            allow_download: boolean;
            api_access: boolean;
            /** @description Whether the caller manages it. */
            manage: boolean;
            /** @description How many other experts of the project the caller can ask at the same time (`experts` in ask). */
            other_experts?: number;
            settings?: components["schemas"]["ExpertSettings"] | null;
            public?: {
                requested: boolean;
                approved: boolean;
                /** @description Whether its documents are public by default (a personal one never is). */
                wanted: boolean;
                /** @description The codes to embed it, when what is public is approved and it has websites. */
                embed: {
                    script: string;
                    iframe: string;
                } | null;
            };
            default?: boolean;
            author?: string;
            space?: {
                used_mb: number;
                project_mb: number;
                limit_mb: number | null;
                max_file_mb: number;
            };
            can_add?: boolean;
            /** @description What its search lacks here and what is noticed, for who manages it. Empty if it has everything. */
            search_notes?: string[];
            /** Format: date-time */
            created_at?: string;
            form?: components["schemas"]["FormField"][];
        };
        ExpertList: {
            /** @constant */
            object: "list";
            data: components["schemas"]["Expert"][];
        };
        /**
         * @description The fields of the form of the expert on the web, with their values. A member who is not an owner does not have
         *     `scope`, `default_visibility`, `embed_origins` or `embed_members` (their experts are personal); without what
         *     is public, `default_visibility`, `embed_origins` and `embed_members` are missing too. The dates, in local time
         *     (`YYYY-MM-DDTHH:MM`).
         */
        ExpertSettings: {
            name?: string;
            description?: string;
            /** @enum {string} */
            scope?: "personal" | "project";
            instructions?: string;
            contact?: string;
            /** @enum {string} */
            default_visibility?: "public" | "restricted";
            /** @description YYYY-MM-DDTHH:MM, or empty */
            chat_opens_at?: string;
            /** @description YYYY-MM-DDTHH:MM, or empty */
            chat_closes_at?: string;
            allow_download?: boolean;
            /** @enum {string} */
            template?: "study" | "norms";
            without_documents?: boolean;
            allow_general_knowledge?: boolean;
            allow_exercises?: boolean;
            model?: string;
            describe_figures?: boolean;
            /** @description Websites (https://name.domain) that can embed it and call this API from the browser. */
            embed_origins?: string[];
            embed_members?: boolean;
            /** @description «API access»: without it, the keys, the tokens and the other websites do not use it. */
            api_access?: boolean;
            /**
             * @description Of a notebook (`NotebookSettings`), through `collections/{c}`.
             * @enum {string}
             */
            chat_goal?: "default" | "learning" | "custom";
            /**
             * @description Of a notebook.
             * @enum {string}
             */
            answer_length?: "default" | "longer" | "shorter";
        };
        /** @description The settings that change (or, when creating it, those given; the rest takes the initial values of the form). When creating it, `accept_terms` is required. */
        ExpertWrite: components["schemas"]["ExpertSettings"] & {
            /** @description I accept the terms of use: only my own material or with a licence that allows it. */
            accept_terms?: boolean;
            /** @description A list of websites, or a text with one per line. */
            embed_origins?: string[] | string | null;
            chat_opens_at?: string | null;
            chat_closes_at?: string | null;
        };
        /** @description Other experts of the same project that are asked at the same time (the one of the route rules), or `"all"`, all those that the caller can use. */
        ExpertsScope: string[] | "all";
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
        JobDocumentList: {
            /** @constant */
            object: "list";
            data: {
                n: number;
                file: string;
                title: string;
                status: string;
                pages: number | null;
                reading: string | null;
                quality: string | null;
                doubts: number;
                /** @description The first sentence of its summary. */
                about: string | null;
                /** @description Why it failed or was skipped. */
                reason: string | null;
                reused: boolean;
                /** @description Its number in «My documents», or in those of the team. */
                my_document: number | null;
            }[];
        };
        Material: {
            id: number;
            /** @enum {string} */
            kind: "overview" | "study_guide" | "briefing" | "faq" | "timeline" | "mind_map" | "flashcards" | "quiz" | "audio";
            kind_label: string;
            title: string;
            /** @enum {string} */
            status: "pending" | "ready" | "failed";
            status_label: string;
            error: string;
            options: Record<string, unknown>;
            /** @description Whether the sources did not fit whole and the start of each one was read. */
            partial: boolean;
            /** @description The template that it was made with, with its version. */
            template: string;
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            finished_at: string | null;
            api: string;
            /** @description The route of the audio of the audio overview, when it is ready. */
            audio: string | null;
            /** @description Whether only who made it sees it: that of a member in a notebook of the project. */
            private: boolean;
            /** @description Whether the caller can delete it. */
            deletable: boolean;
            /**
             * @description When it is ready, with the form of its kind; its texts cite the sources of `sources` with [n]. `overview`:
             *     `title`, `summary`, `questions`. `study_guide` and `briefing`: `title`, `markdown`. `faq`: `items`
             *     (`question`, `answer`). `timeline`: `events` (`date`, `event`) and `people` (`name`, `role`). `mind_map`:
             *     `root` (`label`, `children`, up to three levels). `flashcards`: `cards` (`front`, `back`). `quiz`:
             *     `questions` (`question`, `options`, `answer`, the position of the right one, `hint`, `explanation`).
             *     `audio`: `turns` (`speaker`, A or B, and `text`) and `seconds`.
             */
            result?: Record<string, unknown> | null;
            /** @description The fragments that it read, numbered as it cites them. */
            sources?: components["schemas"]["Source"][];
        };
        MaterialList: {
            /** @constant */
            object: "list";
            data: components["schemas"]["Material"][];
            kinds: {
                kind: string;
                title: string;
                options: string[];
            }[];
        };
        MaterialRequest: {
            /** @enum {string} */
            kind: "study_guide" | "briefing" | "faq" | "timeline" | "mind_map" | "flashcards" | "quiz" | "audio";
            /** @description What each one admits (the `options` of `kinds` in the list). */
            options?: {
                /** @description About what, in the words of the person. */
                focus?: string;
                /** @enum {string} */
                difficulty?: "easy" | "medium" | "hard";
                /** @enum {string} */
                count?: "fewer" | "standard" | "more";
                /**
                 * @description Of the audio overview.
                 * @enum {string}
                 */
                format?: "deep_dive" | "brief" | "critique" | "debate";
                /**
                 * @description Of the audio overview.
                 * @enum {string}
                 */
                length?: "short" | "default" | "long";
            };
            /** @description Only of those sources; null, of all. */
            documents?: number[] | null;
        };
        NormRef: {
            id: number;
            title: string;
        };
        Note: {
            id: number;
            title: string;
            text: string;
            sources: Record<string, unknown>[];
            /** @enum {string} */
            origin: "written" | "answer" | "material";
            /** @description The source that was made with it, if any. */
            document: number | null;
            /** @description Whether only who wrote it sees it: that of a member in a notebook of the project. */
            private: boolean;
            /** @description Whether the caller can change or delete it. */
            editable: boolean;
            /** Format: date-time */
            created_at: string;
            /** Format: date-time */
            updated_at: string;
            api: string;
        };
        NoteList: {
            /** @constant */
            object: "list";
            data: components["schemas"]["Note"][];
        };
        NoteWrite: {
            title?: string;
            /** @description In Markdown, with the citations [n] of its sources. */
            text?: string;
            /** @description The sources that it cites, with the form of those of an answer (`Source`). */
            sources?: Record<string, unknown>[];
            /** @enum {string} */
            origin?: "written" | "answer" | "material";
        };
        Notebook: {
            id: string;
            /** @constant */
            kind: "notebook";
            name: string;
            project: {
                id: string;
                address: string;
                name: string;
            };
            /** @description Its page in queve. */
            url: string;
            /** @description Its route in this API: `notebooks/{n}`. */
            api: string;
            /** @description The route of its sources: `collections/{c}/documents`. */
            documents: string;
            /** @description The route of its questions: `collections/{c}/ask`. */
            ask: string;
            search: string;
            /** @description How many sources it has. */
            sources: number;
            sources_max: number;
            /** @description Whether it has some source ready to be asked. */
            has_documents: boolean;
            /** @enum {string} */
            chat_goal: "default" | "learning" | "custom";
            /** @enum {string} */
            answer_length: "default" | "longer" | "shorter";
            model: string;
            /** @description Whether the audio overview can be asked for (the project offers speech). */
            audio: boolean;
            /** @description Why there is none in this installation, to say it on the screen (empty if the installation has speech). */
            audio_missing: string;
            /** @description How long it may take, to say it on the screen, if here the voice is made when there is room and not at once (empty if it is not said). */
            audio_waits: string;
            /** @description Why its sources, or some of them, are searched only by words, to say it on the screen (empty if they are also searched by meaning). */
            words_only: string;
            /** @description Whether the caller can change it (add sources, its settings, delete it). */
            manage: boolean;
            can_add: boolean;
            /**
             * @description Personal (only of its author) or of the project (of all its members).
             * @enum {string}
             */
            scope: "personal" | "project";
            /** @description In one of the project, what its members see, whether they download the originals of its sources and whether they make their own materials. */
            sharing: null | {
                /** @enum {string} */
                view: "notebook" | "chat";
                download: boolean;
                materials: boolean;
            };
            /** @description Whether the caller can share it with the members or stop sharing it. */
            can_share: boolean;
            /** @description Whether the caller makes and deletes the materials of the notebook and writes its notes (if not, their notes and their materials are private). */
            edits: boolean;
            /** @description Whether the caller makes materials: those of the notebook or, a member if allowed, their own, private. */
            can_make: boolean;
            /** @description Whether the caller sees its sources, its materials and its notes, or only its chat. */
            studio: boolean;
            /** @description The summary of its sources, with three questions, which is made by itself when they change. */
            overview: components["schemas"]["Material"] | null;
            /** Format: date-time */
            created_at: string;
            space: {
                used_mb: number;
                limit_mb: number | null;
                max_file_mb: number;
            };
            settings?: components["schemas"]["NotebookSettings"];
            form?: components["schemas"]["FormField"][];
        };
        NotebookList: {
            /** @constant */
            object: "list";
            data: (components["schemas"]["Notebook"] & {
                /** @description The summary of its overview, when it is ready, as plain text. */
                summary: string;
            })[];
            project: {
                id: string;
                address: string;
                name: string;
                active: boolean;
                /** @description Whether the project offers the notebooks. */
                offered: boolean;
                /** @description Whether it is the personal project of the caller. */
                personal: boolean;
                /** @description Whether its notebooks can make audio overviews. */
                audio: boolean;
                /** @description How many notebooks a member can have (null for an owner). */
                member_limit: number | null;
                /** @description The space of each member for their sources, the same as that of their experts (null for an owner). */
                member_limit_mb: number | null;
                member_used_mb: number | null;
            };
            can_create: boolean;
            member: boolean;
            members_create: boolean;
            /** @description Why the caller cannot create a notebook in a project that offers them (their limit, or that the members no longer create), or empty. */
            refusal: string;
            form?: components["schemas"]["FormField"][];
        };
        /**
         * @description The fields of the form of the notebook on the web, with their values: its name and how its chat answers, like
         *     «Set up the chat» of Gemini Notebook. With the goal `custom`, its instructions are required.
         */
        NotebookSettings: {
            name?: string;
            /**
             * @description Default, learning guide or custom (with `instructions`).
             * @enum {string}
             */
            chat_goal?: "default" | "learning" | "custom";
            instructions?: string;
            /** @enum {string} */
            answer_length?: "default" | "longer" | "shorter";
            model?: string;
            allow_general_knowledge?: boolean;
            allow_exercises?: boolean;
            describe_figures?: boolean;
        };
        NotebookSharing: {
            /** @enum {string} */
            scope: "personal" | "project";
            /**
             * @description What its members see: the whole notebook or only the chat.
             * @enum {string}
             */
            view: "notebook" | "chat";
            /** @description Whether the members download the originals of its sources. */
            download: boolean;
            /** @description Whether each member makes their own materials, private and charged to them (with «The whole notebook»). */
            materials: boolean;
            can_share: boolean;
            notebook: string;
            api: string;
        };
        NotebookSharingWrite: {
            /** @enum {string} */
            scope: "personal" | "project";
            /** @enum {string} */
            view?: "notebook" | "chat";
            download?: boolean;
            materials?: boolean;
        };
        OutlineItem: {
            level: number;
            title: string;
            anchor: string;
        };
        Preview: {
            html: string;
            outline: components["schemas"]["OutlineItem"][];
        };
        ProjectExperts: {
            /** @constant */
            object: "list";
            data: (components["schemas"]["Expert"] & {
                /** @description Whether the caller uses it (the others, they manage). */
                usable: boolean;
                /** @description How many documents it has, published or not. */
                documents: number;
            })[];
            project: {
                id: string;
                address: string;
                name: string;
                active: boolean;
                /** @description Whether the project offers the experts. */
                offered: boolean;
                limit_mb: number | null;
                /** @description The space used by its experts; for who manages the project. */
                used_mb: number | null;
                /** @description The space of each member, if the caller creates as a member. */
                member_limit_mb: number | null;
                member_used_mb: number | null;
                /** @description How many experts each member can have, if the caller creates as a member. */
                member_max: number | null;
            };
            can_create: boolean;
            /** @description Whether the caller creates as a member: their experts are personal, with the limits of each member. */
            member: boolean;
            /** @description Whether the caller manages the project. */
            manage: boolean;
            /** @description Whether the members can create their own experts in the project. */
            members_create: boolean;
            /** @description The default expert of the project. */
            default: string | null;
            form?: components["schemas"]["FormField"][];
        };
        Question: {
            question: string;
            /** @description The previous turns, which the client keeps. */
            history?: {
                /** @enum {string} */
                role: "user" | "assistant";
                content: string;
            }[];
            /** @description Only in those documents. */
            documents?: number[];
            experts?: components["schemas"]["ExpertsScope"];
            /** @default false */
            stream?: boolean;
        };
        RepealList: {
            /** @constant */
            object: "list";
            data: {
                document: components["schemas"]["NormRef"];
                by: components["schemas"]["NormRef"];
                /** @description The sentence that says it. */
                quote: string;
            }[];
        };
        SearchResult: {
            query: string;
            /** @description Whether the best fragment passes the confidence threshold. */
            confident: boolean;
            reranked: boolean;
            results: components["schemas"]["Source"][];
        };
        Source: {
            /** @description The number with which the answer cites it: [n]. */
            n: number;
            /** @description Its title. */
            document: string;
            document_id: number;
            section: string;
            /** @description The path of sections. */
            path: string;
            page: number | null;
            /** @description The viewer of queve at that point, with the passage highlighted. */
            url: string;
            chunk: number | null;
            text: string;
            score: number;
            /** @description Brought by a cross-reference of another fragment (norms). */
            related: boolean;
            /** @description Its expert. */
            collection: string;
            boxes: number[][];
            /** @description The sentence that the agent cites, checked in the document. */
            quote?: string;
        };
        Validation: {
            valid: boolean;
            fields: {
                [key: string]: string[];
            };
        };
        Version: {
            number: number;
            /** @enum {string} */
            status: "converting" | "review" | "indexing" | "published" | "superseded" | "failed";
            status_label: string;
            error: string;
            warnings: {
                text: string;
                pages: number[];
            }[];
            file: string;
            source: string;
            converter: string;
            pages: number;
            /** Format: date-time */
            created_at: string;
            corrected: boolean;
            /** @enum {string|null} */
            view_pdf: "pending" | "ready" | "failed" | null;
            view_pdf_error: string;
            published: boolean;
            /** Format: date-time */
            published_at: string | null;
            api: string;
            /** @description The route of its original. */
            original: string | null;
            /** @description The route of its PDF of the viewer, if it has one. */
            pdf: string | null;
        };
        VersionReview: components["schemas"]["Version"] & {
            document: {
                id: number;
                slug: string;
                title: string;
                url: string;
            };
            collection: {
                id: string;
                /** @enum {string} */
                kind: "expert" | "notebook" | "my_documents" | "team_documents";
                name: string;
                url: string;
            };
            /** @description The collection, with its former name. */
            expert: {
                id: string;
                name: string;
                url: string;
            };
            /** @description The text that is indexed and seen (the correction, if there is one). */
            markdown: string;
            /** @description The one of the conversion. */
            converted: string;
            html: string;
            outline: components["schemas"]["OutlineItem"][];
            editable: boolean;
        };
        /** @description A work as it was read from its references (and completed by its DOI). It only carries what is known of it. */
        Work: {
            title?: string;
            authors?: {
                family: string;
                given: string;
            }[];
            year?: number;
            container?: string;
            doi?: string;
            url?: string;
            raw?: string;
            open_access?: boolean;
            oa_url?: string;
        } & {
            [key: string]: unknown;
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
    estimateDocumentsBatch: {
        requestBody: {
            content: {
                "multipart/form-data": {
                    file?: string[];
                    file_id?: string[];
                    documents?: string;
                    batch?: string;
                    mode?: string;
                } & {
                    [key: string]: string;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["DocumentsEstimate"];
                };
            };
        };
    };
    listBatchDocuments: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["JobDocumentList"];
                };
            };
        };
    };
    getBatchDocumentResult: {
        responses: {
            200: {
                content: {
                    "text/markdown": string;
                    "application/json": Record<string, unknown>;
                    "application/x-bibtex": string;
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": string;
                    "application/x-tex": string;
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
    listAllExperts: {
        responses: {
            200: {
                content: {
                    "application/json": {
                        object: "list";
                        data: components["schemas"]["AdminExpert"][];
                        has_more: boolean;
                        next_cursor: string | null;
                        pending: components["schemas"]["AdminExpert"][];
                    };
                };
            };
        };
    };
    listExperts: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["ExpertList"];
                };
            };
        };
    };
    getExpert: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Expert"];
                };
            };
        };
    };
    deleteExpert: {
        responses: {
            204: {
            };
        };
    };
    updateExpert: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExpertWrite"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Expert"] | components["schemas"]["Validation"];
                };
            };
        };
    };
    listExpertDocuments: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["DocumentList"];
                };
            };
        };
    };
    addExpertDocuments: {
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["DocumentUpload"];
                "application/json": components["schemas"]["DocumentImport"];
            };
        };
        responses: {
            201: {
                content: {
                    "application/json": components["schemas"]["DocumentsAdded"];
                };
            };
        };
    };
    batchExpertDocuments: {
        requestBody: {
            content: {
                "application/json": {
                    action: "publish" | "folder" | "public" | "restricted" | "remove";
                    documents: number[];
                    folder?: string;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["BatchResult"];
                };
            };
        };
    };
    orderExpertDocuments: {
        requestBody: {
            content: {
                "application/json": {
                    documents: number[];
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["DocumentList"];
                };
            };
        };
    };
    copyExpertDocuments: {
        requestBody: {
            content: {
                "application/json": {
                    from: string;
                    documents: number[];
                };
            };
        };
        responses: {
            201: {
                content: {
                    "application/json": components["schemas"]["DocumentsAdded"];
                };
            };
        };
    };
    getExpertDocument: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
        };
    };
    removeExpertDocument: {
        responses: {
            204: {
            };
        };
    };
    updateExpertDocument: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["DocumentSettings"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
        };
    };
    getExpertDocumentPdf: {
        responses: {
            200: {
                content: {
                    "application/pdf": string;
                };
            };
            206: {
                content: {
                    "application/pdf": string;
                };
            };
        };
    };
    getExpertDocumentOriginal: {
        responses: {
            200: {
                content: {
                    "*/*": string;
                };
            };
        };
    };
    getExpertDocumentAsset: {
        responses: {
            200: {
                content: {
                    "*/*": string;
                };
            };
        };
    };
    getExpertChunk: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Chunk"];
                };
            };
        };
    };
    getExpertElement: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Element"];
                };
            };
        };
    };
    addExpertDocumentVersion: {
        requestBody: {
            content: {
                "multipart/form-data": {
                    file?: string;
                    file_id?: string;
                    source?: string;
                };
                "application/json": {
                    url?: string;
                };
            };
        };
        responses: {
            201: {
                headers: {
                    Location?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VersionReview"];
                };
            };
        };
    };
    getExpertDocumentVersion: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["VersionReview"];
                };
            };
        };
    };
    correctExpertDocumentVersion: {
        requestBody: {
            content: {
                "application/json": {
                    markdown: string;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["VersionReview"];
                };
            };
        };
    };
    previewExpertDocumentVersion: {
        requestBody: {
            content: {
                "application/json": {
                    markdown: string;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Preview"];
                };
            };
        };
    };
    publishExpertDocumentVersion: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["VersionReview"];
                };
            };
        };
    };
    getExpertDocumentVersionAsset: {
        responses: {
            200: {
                content: {
                    "*/*": string;
                };
            };
        };
    };
    getExpertDocumentVersionOriginal: {
        responses: {
            200: {
                content: {
                    "*/*": string;
                };
            };
        };
    };
    getExpertDocumentVersionPdf: {
        responses: {
            200: {
                content: {
                    "application/pdf": string;
                };
            };
            206: {
                content: {
                    "application/pdf": string;
                };
            };
        };
    };
    decideExpertPublic: {
        requestBody: {
            content: {
                "application/json": {
                    decision: "approve" | "reject";
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Expert"];
                };
            };
        };
    };
    searchExpert: {
        requestBody: {
            content: {
                "application/json": {
                    query: string;
                    documents?: number[];
                    experts?: components["schemas"]["ExpertsScope"];
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["SearchResult"];
                };
            };
        };
    };
    listExpertRepeals: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["RepealList"];
                };
            };
        };
    };
    decideExpertRepeal: {
        requestBody: {
            content: {
                "application/json": {
                    document: number;
                    by: number;
                    repealed: boolean;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["RepealList"];
                };
            };
        };
    };
    listExpertConversations: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["ConversationList"];
                };
            };
        };
    };
    deleteExpertConversations: {
        responses: {
            204: {
            };
        };
    };
    getExpertConversation: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Conversation"];
                };
            };
        };
    };
    saveExpertConversation: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConversationWrite"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Conversation"];
                };
            };
            201: {
                content: {
                    "application/json": components["schemas"]["Conversation"];
                };
            };
        };
    };
    deleteExpertConversation: {
        responses: {
            204: {
            };
        };
    };
    askExpert: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["Question"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Answer"];
                    "text/event-stream": string;
                };
            };
        };
    };
    getCollection: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Expert"];
                };
            };
        };
    };
    deleteCollection: {
        responses: {
            204: {
            };
        };
    };
    updateCollection: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExpertWrite"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Expert"] | components["schemas"]["Validation"];
                };
            };
        };
    };
    getCollectionApp: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["AppBoot"];
                };
            };
        };
    };
    listCollectionDocuments: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["DocumentList"];
                };
            };
        };
    };
    addCollectionDocuments: {
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["DocumentUpload"];
                "application/json": components["schemas"]["DocumentImport"];
            };
        };
        responses: {
            201: {
                content: {
                    "application/json": components["schemas"]["DocumentsAdded"];
                };
            };
        };
    };
    batchCollectionDocuments: {
        requestBody: {
            content: {
                "application/json": {
                    action: "publish" | "folder" | "public" | "restricted" | "remove";
                    documents: number[];
                    folder?: string;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["BatchResult"];
                };
            };
        };
    };
    orderCollectionDocuments: {
        requestBody: {
            content: {
                "application/json": {
                    documents: number[];
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["DocumentList"];
                };
            };
        };
    };
    copyCollectionDocuments: {
        requestBody: {
            content: {
                "application/json": {
                    from: string;
                    documents: number[];
                };
            };
        };
        responses: {
            201: {
                content: {
                    "application/json": components["schemas"]["DocumentsAdded"];
                };
            };
        };
    };
    getCollectionDocument: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
        };
    };
    removeCollectionDocument: {
        responses: {
            204: {
            };
        };
    };
    updateCollectionDocument: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["DocumentSettings"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
        };
    };
    getCollectionDocumentPdf: {
        responses: {
            200: {
                content: {
                    "application/pdf": string;
                };
            };
            206: {
                content: {
                    "application/pdf": string;
                };
            };
        };
    };
    getCollectionDocumentOriginal: {
        responses: {
            200: {
                content: {
                    "*/*": string;
                };
            };
        };
    };
    getCollectionDocumentAsset: {
        responses: {
            200: {
                content: {
                    "*/*": string;
                };
            };
        };
    };
    getCollectionChunk: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Chunk"];
                };
            };
        };
    };
    getCollectionElement: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Element"];
                };
            };
        };
    };
    addCollectionDocumentVersion: {
        requestBody: {
            content: {
                "multipart/form-data": {
                    file?: string;
                    file_id?: string;
                    source?: string;
                };
                "application/json": {
                    url?: string;
                };
            };
        };
        responses: {
            201: {
                headers: {
                    Location?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VersionReview"];
                };
            };
        };
    };
    getCollectionDocumentVersion: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["VersionReview"];
                };
            };
        };
    };
    correctCollectionDocumentVersion: {
        requestBody: {
            content: {
                "application/json": {
                    markdown: string;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["VersionReview"];
                };
            };
        };
    };
    previewCollectionDocumentVersion: {
        requestBody: {
            content: {
                "application/json": {
                    markdown: string;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Preview"];
                };
            };
        };
    };
    publishCollectionDocumentVersion: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["VersionReview"];
                };
            };
        };
    };
    getCollectionDocumentVersionOriginal: {
        responses: {
            200: {
                content: {
                    "*/*": string;
                };
            };
        };
    };
    getCollectionDocumentVersionAsset: {
        responses: {
            200: {
                content: {
                    "*/*": string;
                };
            };
        };
    };
    getCollectionDocumentVersionPdf: {
        responses: {
            200: {
                content: {
                    "application/pdf": string;
                };
            };
            206: {
                content: {
                    "application/pdf": string;
                };
            };
        };
    };
    searchCollection: {
        requestBody: {
            content: {
                "application/json": {
                    query: string;
                    documents?: number[];
                    experts?: components["schemas"]["ExpertsScope"];
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["SearchResult"];
                };
            };
        };
    };
    askCollection: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["Question"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Answer"];
                    "text/event-stream": string;
                };
            };
        };
    };
    getProjectApp: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["AppBoot"];
                };
            };
        };
    };
    listProjectExperts: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["ProjectExperts"];
                };
            };
        };
    };
    createExpert: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExpertWrite"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Validation"];
                };
            };
            201: {
                headers: {
                    Location?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Expert"];
                };
            };
        };
    };
    setDefaultExpert: {
        requestBody: {
            content: {
                "application/json": {
                    expert: string | null;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": {
                        expert: string | null;
                    };
                };
            };
        };
    };
    listProjectNotebooks: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["NotebookList"];
                };
            };
        };
    };
    createNotebook: {
        requestBody?: {
            content: {
                "application/json": components["schemas"]["NotebookSettings"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Validation"];
                };
            };
            201: {
                headers: {
                    Location?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Notebook"];
                };
            };
        };
    };
    getNotebook: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Notebook"];
                };
            };
        };
    };
    deleteNotebook: {
        responses: {
            204: {
            };
        };
    };
    updateNotebook: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["NotebookSettings"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Notebook"] | components["schemas"]["Validation"];
                };
            };
        };
    };
    getNotebookSharing: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["NotebookSharing"];
                };
            };
        };
    };
    shareNotebook: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["NotebookSharingWrite"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["NotebookSharing"];
                };
            };
        };
    };
    listNotebookConversations: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["ConversationList"];
                };
            };
        };
    };
    deleteNotebookConversations: {
        responses: {
            204: {
            };
        };
    };
    getNotebookConversation: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Conversation"];
                };
            };
        };
    };
    saveNotebookConversation: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConversationWrite"];
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Conversation"];
                };
            };
            201: {
                content: {
                    "application/json": components["schemas"]["Conversation"];
                };
            };
        };
    };
    deleteNotebookConversation: {
        responses: {
            204: {
            };
        };
    };
    listNotebookNotes: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["NoteList"];
                };
            };
        };
    };
    createNotebookNote: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["NoteWrite"];
            };
        };
        responses: {
            201: {
                headers: {
                    Location?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Note"];
                };
            };
        };
    };
    getNotebookNote: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Note"];
                };
            };
        };
    };
    deleteNotebookNote: {
        responses: {
            204: {
            };
        };
    };
    updateNotebookNote: {
        requestBody: {
            content: {
                "application/json": {
                    title?: string;
                    text?: string;
                };
            };
        };
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Note"];
                };
            };
        };
    };
    noteToSource: {
        responses: {
            201: {
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
        };
    };
    listNotebookMaterials: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["MaterialList"];
                };
            };
        };
    };
    requestNotebookMaterial: {
        requestBody: {
            content: {
                "application/json": components["schemas"]["MaterialRequest"];
            };
        };
        responses: {
            201: {
                headers: {
                    Location?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Material"];
                };
            };
        };
    };
    getNotebookMaterial: {
        responses: {
            200: {
                content: {
                    "application/json": components["schemas"]["Material"];
                };
            };
        };
    };
    deleteNotebookMaterial: {
        responses: {
            204: {
            };
        };
    };
    getNotebookMaterialAudio: {
        responses: {
            200: {
                content: {
                    "audio/mpeg": string;
                };
            };
            206: {
                content: {
                    "audio/mpeg": string;
                };
            };
        };
    };
    materialToSource: {
        responses: {
            201: {
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
        };
    };
}
