/* GENERATED FILE — do not edit. Source: docs/api/openapi-civic.json. Run `npm run gen:api`. */
export interface paths {
    "/api/civic/categories": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Active report categories (cached 60 s)
         * @description Any signed-in role. Active categories ordered by `sort_order` (Redis `civic:categories`,
         *     60 s, D5-2; read from PostgreSQL when Redis is down).
         */
        get: operations["categories_api_civic_categories_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/zones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * City zones with their GeoJSON boundary
         * @description MANAGER. Every zone (active or not) ordered by `id`; `boundary` is a GeoJSON Polygon.
         */
        get: operations["zones_api_civic_zones_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/media/upload-urls": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Presigned PUT URLs for 1-3 photos (report, dispute or completion)
         * @description `INITIAL`: CITIZEN with `kyc_status = VERIFIED` (403 `KYC_REQUIRED`). `DISPUTE`: the
         *     ticket's reporter (403 `NOT_TICKET_REPORTER`). `COMPLETION`: a WORKER of the crew holding
         *     the ticket's ACTIVE work order (403 `NOT_ASSIGNED_CREW`). Another role for the type → 403
         *     `AUTH_ROLE_FORBIDDEN`. `ticket_id` is required for DISPUTE/COMPLETION (422). Keys are
         *     `uploads/{sub}/{uuid}.jpg`; PUT each photo (JPEG, at most `max_bytes`) with exactly
         *     `headers` and no Authorization header before the URL expires (15 min).
         */
        post: operations["upload_urls_api_civic_media_upload_urls_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/tickets/nearby": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Closest open ticket of a category within 30 m (FR-05 pre-check)
         * @description CITIZEN with `kyc_status = VERIFIED` (else 403 `KYC_REQUIRED`). `{match: null}` when no
         *     open ticket of the category is within 30 m. Outside Egypt or an unknown/inactive
         *     `category_id` → 422 `VALIDATION_FAILED`. `photo_url` is a presigned GET (15 min).
         */
        get: operations["nearby_api_civic_tickets_nearby_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/tickets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Tickets for the triage queue and the civic map, newest first
         * @description DISPATCHER, MANAGER. Filters combine with AND. A bad `bbox` or `cursor` → 422
         *     `VALIDATION_FAILED`.
         */
        get: operations["list_tickets_api_civic_tickets_get"];
        put?: never;
        /**
         * Queue a new report or an upvote (FR-03, FR-05, ASR-05)
         * @description CITIZEN with `kyc_status = VERIFIED`. Report: `category_id` + 1-3 `media_keys`; upvote:
         *     `upvote_ticket_id` + 0-3. Errors: 403 `KYC_REQUIRED`, 403 `MEDIA_KEY_NOT_OWNED`,
         *     422 `VALIDATION_FAILED`, 422 `IDEMPOTENCY_KEY_REUSED`, 503 `INTAKE_UNAVAILABLE`
         *     (retryable, `Retry-After: 5`). Poll the receipt for the result.
         */
        post: operations["submit_api_civic_tickets_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/receipts/{receipt_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Result of a queued submission
         * @description CITIZEN (owner). `QUEUED` → `ACCEPTED` | `MERGED` (with `ticket_id`) | `FAILED` (with
         *     `failure_code`). Not yours, unknown or older than 24 h → 404 `RECEIPT_NOT_FOUND`.
         */
        get: operations["receipt_api_civic_receipts__receipt_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/tickets/mine": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Tickets I reported or upvoted, newest first
         * @description CITIZEN. `source` = `REPORTER` or `UPVOTE`. A bad cursor → 422 `VALIDATION_FAILED`.
         */
        get: operations["mine_api_civic_tickets_mine_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/tickets/{ticket_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * One ticket with its status history and photos
         * @description CITIZEN (only tickets they reported or upvoted), DISPATCHER, MANAGER (all), WORKER
         *     (tickets with a work order of their crew). Otherwise 404 `TICKET_NOT_FOUND`. Photos are
         *     presigned GETs (15 min); `history` is ordered by `changed_at`.
         */
        get: operations["ticket_api_civic_tickets__ticket_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** CategoryOut */
        CategoryOut: {
            /** Id */
            id: number;
            /** Code */
            code: string;
            /** Name */
            name: string;
            /** Department Id */
            department_id: number;
            /** Sla Hours */
            sla_hours: number;
        };
        /**
         * FieldError
         * @description One entry of ``errors`` on a 422 validation problem.
         */
        FieldError: {
            /** Field */
            field: string;
            /** Code */
            code: string;
            /** Message */
            message: string;
        };
        /** GeoJsonPolygon */
        GeoJsonPolygon: {
            /**
             * Type
             * @constant
             */
            type: "Polygon";
            /**
             * Coordinates
             * @description Linear rings of [lng, lat] positions (RFC 7946).
             */
            coordinates: number[][][];
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** HistoryOut */
        HistoryOut: {
            from_status: components["schemas"]["TicketStatus"] | null;
            to_status: components["schemas"]["TicketStatus"];
            /** Actor Role */
            actor_role: string;
            /** Reason */
            reason: string | null;
            /**
             * Changed At
             * Format: date-time
             */
            changed_at: string;
        };
        /**
         * LatLng
         * @description WGS 84 decimal degrees.
         */
        LatLng: {
            /**
             * Lat
             * @example 30.0444
             */
            lat: number;
            /**
             * Lng
             * @example 31.2357
             */
            lng: number;
        };
        /**
         * MediaType
         * @description ``ticket_media.media_type`` and the ``media_type`` of ``POST /media/upload-urls``.
         * @enum {string}
         */
        MediaType: "INITIAL" | "COMPLETION" | "DISPUTE";
        /** MyTicketItem */
        MyTicketItem: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Category Id */
            category_id: number;
            status: components["schemas"]["TicketStatus"];
            location: components["schemas"]["LatLng"];
            /** Landmark Text */
            landmark_text: string | null;
            /** Upvote Count */
            upvote_count: number;
            source: components["schemas"]["TicketSource"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** MyTicketPage */
        MyTicketPage: {
            /**
             * Next Cursor
             * @description Opaque cursor of the next page; null on the last page.
             */
            next_cursor: string | null;
            /** Items */
            items: components["schemas"]["MyTicketItem"][];
        };
        /** NearbyMatchOut */
        NearbyMatchOut: {
            /**
             * Ticket Id
             * Format: uuid
             */
            ticket_id: string;
            status: components["schemas"]["TicketStatus"];
            /**
             * Distance M
             * @description Rounded to 0.1 m.
             */
            distance_m: number;
            /** Upvote Count */
            upvote_count: number;
            /**
             * Photo Url
             * @description Presigned GET (15 min) of the earliest INITIAL photo, or null.
             */
            photo_url: string | null;
        };
        /** NearbyOut */
        NearbyOut: {
            match: components["schemas"]["NearbyMatchOut"] | null;
        };
        /** PhotoOut */
        PhotoOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            media_type: components["schemas"]["MediaType"];
            /**
             * Url
             * @description Presigned GET URL (15 min).
             */
            url: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /** Captured At */
            captured_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * Problem
         * @description RFC 9457 problem details + CityPulse members. Extra members are allowed.
         */
        Problem: {
            /**
             * Type
             * @description URI identifying the problem type
             */
            type: string;
            /** Title */
            title: string;
            /** Status */
            status: number;
            /** Detail */
            detail?: string | null;
            /** Instance */
            instance?: string | null;
            /**
             * Code
             * @description Stable machine-readable error code (SAD Tables 4.10-4.11)
             */
            code: string;
            /** Trace Id */
            trace_id: string;
            /**
             * Retryable
             * @default false
             */
            retryable: boolean;
            /** Errors */
            errors?: components["schemas"]["FieldError"][] | null;
        } & {
            [key: string]: unknown;
        };
        /** QueuedOut */
        QueuedOut: {
            /**
             * Receipt Id
             * Format: uuid
             */
            receipt_id: string;
            /**
             * Status
             * @constant
             */
            status: "QUEUED";
            /**
             * Poll
             * @example /api/civic/receipts/5f0c…
             */
            poll: string;
        };
        /** ReceiptOut */
        ReceiptOut: {
            /**
             * Receipt Id
             * Format: uuid
             */
            receipt_id: string;
            status: components["schemas"]["ReceiptStatus"];
            /** Ticket Id */
            ticket_id: string | null;
            /** Failure Code */
            failure_code: string | null;
        };
        /**
         * ReceiptStatus
         * @enum {string}
         */
        ReceiptStatus: "QUEUED" | "ACCEPTED" | "MERGED" | "FAILED";
        /** TicketDetailOut */
        TicketDetailOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Category Id */
            category_id: number;
            status: components["schemas"]["TicketStatus"];
            /** Severity */
            severity: string;
            location: components["schemas"]["LatLng"];
            /** Landmark Text */
            landmark_text: string | null;
            /** Upvote Count */
            upvote_count: number;
            /** Zone Id */
            zone_id: number | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Resolved At */
            resolved_at: string | null;
            /** Closed At */
            closed_at: string | null;
            /** @description Citizens: their relation to the ticket. Staff: null. */
            source: components["schemas"]["TicketSource"] | null;
            /** History */
            history: components["schemas"]["HistoryOut"][];
            /** Photos */
            photos: components["schemas"]["PhotoOut"][];
        };
        /** TicketListItem */
        TicketListItem: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Category Id */
            category_id: number;
            status: components["schemas"]["TicketStatus"];
            /** Severity */
            severity: string;
            location: components["schemas"]["LatLng"];
            /** Landmark Text */
            landmark_text: string | null;
            /** Upvote Count */
            upvote_count: number;
            /** Zone Id */
            zone_id: number | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** TicketPage */
        TicketPage: {
            /**
             * Next Cursor
             * @description Opaque cursor of the next page; null on the last page.
             */
            next_cursor: string | null;
            /** Items */
            items: components["schemas"]["TicketListItem"][];
        };
        /**
         * TicketSource
         * @description How a user is linked to a ticket (``ticket_subscribers.source``).
         * @enum {string}
         */
        TicketSource: "REPORTER" | "UPVOTE";
        /**
         * TicketStatus
         * @description All 12 civic ticket states (SAD Table 1.3, architecture.md §3.E).
         * @enum {string}
         */
        TicketStatus: "SUBMITTED" | "TRIAGED" | "ASSIGNED" | "EN_ROUTE" | "IN_PROGRESS" | "RESOLVED" | "CLOSED_VERIFIED" | "CLOSED_AUTO" | "DISPUTED_ESCALATED" | "REOPENED" | "CLOSED_BY_MANAGER" | "REJECTED";
        /**
         * TicketSubmissionIn
         * @description A report (``category_id`` + 1-3 photos) or an upvote (``upvote_ticket_id`` + 0-3).
         */
        TicketSubmissionIn: {
            /**
             * Category Id
             * @description Set for a new report.
             */
            category_id?: number | null;
            /**
             * Upvote Ticket Id
             * @description Set for an upvote.
             */
            upvote_ticket_id?: string | null;
            location: components["schemas"]["LatLng"];
            /** Landmark Text */
            landmark_text?: string | null;
            /** Media Keys */
            media_keys: string[];
        };
        /** UploadItem */
        UploadItem: {
            /**
             * Key
             * @example uploads/1f0c…/9a7e….jpg
             */
            key: string;
            /**
             * Url
             * @description Presigned PUT URL (15 min). Send no Authorization header.
             */
            url: string;
            /**
             * Method
             * @constant
             */
            method: "PUT";
            /**
             * Headers
             * @description Send exactly these headers with the PUT.
             */
            headers: {
                [key: string]: string;
            };
            /**
             * Max Bytes
             * @example 1048576
             */
            max_bytes: number;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
        };
        /** UploadUrlsRequest */
        UploadUrlsRequest: {
            media_type: components["schemas"]["MediaType"];
            /** Count */
            count: number;
            /**
             * Ticket Id
             * @description Required for DISPUTE and COMPLETION.
             */
            ticket_id?: string | null;
        };
        /** UploadUrlsResponse */
        UploadUrlsResponse: {
            /** Items */
            items: components["schemas"]["UploadItem"][];
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        /** ZoneOut */
        ZoneOut: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /** Is Active */
            is_active: boolean;
            boundary: components["schemas"]["GeoJsonPolygon"];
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
    categories_api_civic_categories_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CategoryOut"][];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    zones_api_civic_zones_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ZoneOut"][];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    upload_urls_api_civic_media_upload_urls_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UploadUrlsRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UploadUrlsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    nearby_api_civic_tickets_nearby_get: {
        parameters: {
            query: {
                lat: number;
                lng: number;
                category_id: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NearbyOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    list_tickets_api_civic_tickets_get: {
        parameters: {
            query?: {
                /** @description Repeatable: ?status=A&status=B */
                status?: components["schemas"]["TicketStatus"][] | null;
                zone_id?: number | null;
                category_id?: number | null;
                /** @description min_lng,min_lat,max_lng,max_lat */
                bbox?: string | null;
                limit?: number;
                /** @description next_cursor of the previous page */
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TicketPage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    submit_api_civic_tickets_post: {
        parameters: {
            query?: never;
            header: {
                /** @description UUID; the same key + body within 24 h returns the first receipt. */
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TicketSubmissionIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QueuedOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    receipt_api_civic_receipts__receipt_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                receipt_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReceiptOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    mine_api_civic_tickets_mine_get: {
        parameters: {
            query?: {
                limit?: number;
                /** @description next_cursor of the previous page */
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MyTicketPage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
        };
    };
    ticket_api_civic_tickets__ticket_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                ticket_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TicketDetailOut"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/problem+json": unknown;
                    "application/json": components["schemas"]["Problem"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
