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
         * Report categories (active, cached 60 s; or every category for managers)
         * @description Any signed-in role: active categories of active departments ordered by `sort_order`, `id`
         *     (Redis `civic:categories`, 60 s, D5-2; never cleared explicitly).
         *
         *     `include_inactive=true`: MANAGER only (else `403 AUTH_ROLE_FORBIDDEN`); every category ordered
         *     by `sort_order`, `id`, read from PostgreSQL.
         */
        get: operations["categories_api_civic_categories_get"];
        put?: never;
        /**
         * Create a report category
         * @description MANAGER. `code` `^[A-Z][A-Z0-9_]{1,39}$` (never changed later; duplicate → `409
         *     CODE_ALREADY_EXISTS`); `name` 1-80; `department_id` must exist (inactive allowed); `sla_hours`
         *     1-720; `sort_order` 0-32 767, default the largest + 1. Visible in `GET /categories` within
         *     60 s.
         */
        post: operations["create_category_api_civic_categories_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/categories/{category_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Change or deactivate a report category
         * @description MANAGER. Any of `name`, `department_id`, `sla_hours`, `sort_order`, `is_active` (at least
         *     one; `code` cannot change). Unknown category → `404 NOT_FOUND`. Existing tickets keep their
         *     category.
         */
        patch: operations["update_category_api_civic_categories__category_id__patch"];
        trace?: never;
    };
    "/api/civic/departments": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * All departments ordered by id
         * @description MANAGER. Every department (active or not).
         */
        get: operations["departments_api_civic_departments_get"];
        put?: never;
        /**
         * Create a department
         * @description MANAGER. `code` `^[A-Z][A-Z0-9_]{1,39}$` (never changed later; duplicate → `409
         *     CODE_ALREADY_EXISTS`); `name` 1-80 (QA 5.5: no code change, no restart).
         */
        post: operations["create_department_api_civic_departments_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/departments/{department_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Rename or deactivate a department
         * @description MANAGER. `name` and/or `is_active`. Deactivating hides the department's categories from
         *     `GET /categories` (within 60 s) and intake rejects them. Unknown id → `404 NOT_FOUND`.
         */
        patch: operations["update_department_api_civic_departments__department_id__patch"];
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
        /**
         * Create a city zone
         * @description MANAGER. `name` 1-80; `boundary` a valid GeoJSON Polygon (one closed ring, 4-500
         *     positions, no self-intersection, area > 0) else `422 INVALID_GEOMETRY` (field `boundary`).
         *     Overlapping zones are allowed.
         */
        post: operations["create_zone_api_civic_zones_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/zones/{zone_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Change or deactivate a city zone
         * @description MANAGER. Any of `name`, `boundary`, `is_active`. A new boundary does not re-zone existing
         *     tickets. Unknown id → `404 NOT_FOUND`.
         */
        patch: operations["update_zone_api_civic_zones__zone_id__patch"];
        trace?: never;
    };
    "/api/civic/crews": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * All crews ordered by id
         * @description MANAGER. Every crew (active or not) with its zone and department.
         */
        get: operations["crews_api_civic_crews_get"];
        put?: never;
        /**
         * Create a crew
         * @description MANAGER. `name` 1-80; `zone_id` and `department_id` must exist (inactive allowed), else
         *     `422 VALIDATION_FAILED` naming the field.
         */
        post: operations["create_crew_api_civic_crews_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/crews/{crew_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Change or deactivate a crew
         * @description MANAGER. Any of `name`, `zone_id`, `department_id`, `is_active`. An inactive crew gets no
         *     new assignment (`422 CREW_INACTIVE`); its `ACTIVE` work orders continue. Unknown id → `404
         *     NOT_FOUND`.
         */
        patch: operations["update_crew_api_civic_crews__crew_id__patch"];
        trace?: never;
    };
    "/api/civic/crews/{crew_id}/members": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Members of a crew (leads first)
         * @description MANAGER. Ordered by `is_lead` desc, `joined_at`, `user_id`. Unknown crew → `404
         *     NOT_FOUND`.
         */
        get: operations["members_api_civic_crews__crew_id__members_get"];
        put?: never;
        /**
         * Add a crew member, or update an existing one
         * @description MANAGER. New member → `201`; already a member → `200` with `display_name` / `is_lead`
         *     updated (`is_lead` left out keeps its value). A user may be in several crews.
         *
         *     Civic does not and cannot check the user's role (CLAUDE.md rule 6: no access to
         *     `identity_db`): the console offers only WORKER staff from
         *     `GET /api/identity/staff?role=WORKER` and copies `full_name` into `display_name`.
         */
        post: operations["put_member_api_civic_crews__crew_id__members_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/crews/{crew_id}/members/{user_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Remove a crew member
         * @description MANAGER. Not a member (or unknown crew) → `404 NOT_FOUND`. The worker loses the crew's
         *     work orders at the next `GET /work-orders/mine` and gets `403 NOT_ASSIGNED_CREW` on them.
         */
        delete: operations["remove_member_api_civic_crews__crew_id__members__user_id__delete"];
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
    "/api/civic/tickets/{ticket_id}/triage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Triage a new ticket: set its severity (SUBMITTED → TRIAGED)
         * @description DISPATCHER, MANAGER. `note` is trimmed (≤ 500, empty → null) and kept as the history
         *     reason. Unknown ticket → 404 `TICKET_NOT_FOUND`; not SUBMITTED → 409
         *     `TICKET_INVALID_TRANSITION` with `current_status`.
         */
        post: operations["triage_api_civic_tickets__ticket_id__triage_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/tickets/{ticket_id}/reject": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reject a ticket (SUBMITTED or TRIAGED → REJECTED)
         * @description DISPATCHER, MANAGER. `reason` 1 to 500 characters after trimming (else 422). Every
         *     subscriber gets the `TICKET_REJECTED` push after the commit.
         */
        post: operations["reject_api_civic_tickets__ticket_id__reject_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/tickets/{ticket_id}/assignments": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Assign a crew, or reassign an ASSIGNED ticket to another crew
         * @description DISPATCHER, MANAGER. Unknown or inactive crew → 422 `CREW_INACTIVE`; unknown ticket →
         *     404 `TICKET_NOT_FOUND`. SUBMITTED / TRIAGED / REOPENED → new ACTIVE work order, ticket
         *     ASSIGNED. ASSIGNED with another crew → reassign (old work order CANCELLED, ticket stays
         *     ASSIGNED). Same crew, EN_ROUTE or IN_PROGRESS → 409 `ACTIVE_WORK_ORDER_EXISTS`; any other
         *     state → 409 `TICKET_INVALID_TRANSITION`. The crew members get `WORK_ORDER_ASSIGNED`.
         */
        post: operations["assign_api_civic_tickets__ticket_id__assignments_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/work-orders/mine": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * The caller's crews' active work orders, nearest first when a position is given
         * @description WORKER. Send `lat` and `lng` together (one alone → 422): items are then ordered by
         *     distance and carry `distance_m` (0.1 m); without them, by `assigned_at` with `distance_m:
         *     null`. At most 100 items, no cursor.
         */
        get: operations["my_work_orders_api_civic_work_orders_mine_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/work-orders/{work_order_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start travel (ASSIGNED → EN_ROUTE) or start work (EN_ROUTE → IN_PROGRESS)
         * @description WORKER in the work order's crew (else, or unknown id → 403 `NOT_ASSIGNED_CREW`). Work
         *     order not ACTIVE or ticket not in the action's from-state → 409
         *     `TICKET_INVALID_TRANSITION` with `current_status`.
         */
        post: operations["change_status_api_civic_work_orders__work_order_id__status_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/work-orders/{work_order_id}/completion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Complete the work with a live photo taken at the site (IN_PROGRESS → RESOLVED)
         * @description WORKER in the work order's crew (403 `NOT_ASSIGNED_CREW`). Then: ACTIVE + IN_PROGRESS
         *     (409); `media_key` = `uploads/{your sub}/{uuid}.jpg` (malformed → 422, someone else's →
         *     403 `MEDIA_KEY_NOT_OWNED`); `captured_at` more than 60 s ahead → 422 `VALIDATION_FAILED`;
         *     older than 10 min → 422 `PHOTO_TOO_OLD`; more than 50 m from the ticket → 422
         *     `OUTSIDE_GEOFENCE` with `distance_m`; key already used → 422 (`media_key`). The reporter
         *     gets `TICKET_RESOLVED`, upvoters `TICKET_UPDATED`.
         */
        post: operations["complete_api_civic_work_orders__work_order_id__completion_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/tickets/{ticket_id}/confirmation": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Confirm the repair and rate speed and quality (RESOLVED → CLOSED_VERIFIED)
         * @description CITIZEN, the reporter. Ticket not visible to you → 404 `TICKET_NOT_FOUND`; visible but you
         *     are not the reporter → 403 `NOT_TICKET_REPORTER`; ratings 1 to 5 and `comment` ≤ 500 (422);
         *     not RESOLVED, or the repair is already rated → 409 `TICKET_INVALID_TRANSITION` with
         *     `current_status`. The upvoters get `TICKET_UPDATED`. Answers with your ticket detail.
         */
        post: operations["confirm_api_civic_tickets__ticket_id__confirmation_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/tickets/{ticket_id}/disputes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Dispute the repair with a fresh photo (RESOLVED → DISPUTED_ESCALATED)
         * @description CITIZEN, the reporter (404 / 403 as for the confirmation). `reason` 1 to 500 after
         *     trimming (422); `media_key` malformed → 422, someone else's → 403 `MEDIA_KEY_NOT_OWNED`;
         *     the repair already disputed → 409 `DISPUTE_EXISTS` (checked before the status); not RESOLVED
         *     → 409 `TICKET_INVALID_TRANSITION`; key already used → 422 (`media_key`). No push: managers
         *     see the console's dispute badge.
         */
        post: operations["dispute_api_civic_tickets__ticket_id__disputes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/disputes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Disputes with before, after and dispute photos, newest first
         * @description MANAGER. `before` = the ticket's INITIAL photos, `after` = the resolving work order's
         *     COMPLETION photo, `dispute` = the dispute photo; each a presigned GET (15 min). A bad
         *     `cursor` → 422 `VALIDATION_FAILED`.
         */
        get: operations["list_disputes_api_civic_disputes_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/disputes/{dispute_id}/decision": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Decide a dispute: accept (→ REOPENED) or reject (→ CLOSED_BY_MANAGER)
         * @description MANAGER. Unknown dispute → 404 `NOT_FOUND`; `reason` 1 to 500 after trimming (422);
         *     already decided → 409 `DISPUTE_ALREADY_DECIDED`; ticket not DISPUTED_ESCALATED → 409
         *     `TICKET_INVALID_TRANSITION`. The reporter gets `DISPUTE_DECIDED`, upvoters
         *     `TICKET_UPDATED`.
         */
        post: operations["decide_api_civic_disputes__dispute_id__decision_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/analytics/heatmap": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Open-defect heatmap (GeoJSON, 0.002° cells)
         * @description MANAGER. No `from`/`to` → `mv_defect_heatmap`, open now (`source: "view"`). `from` or `to`
         *     given → live `civic.tickets`: open now and reported in `[from, to)` (`source: "live"`).
         *     Without `category_id` the cells sum every category (`category_id: null`). At most 5 000
         *     features, largest `open_count` first; `truncated: true` when cut.
         */
        get: operations["heatmap_api_civic_analytics_heatmap_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/analytics/response-times": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Response-time percentiles by crew or category
         * @description MANAGER. From `mv_response_times` with `resolved_at` in `[from, to)`: p50 / p90 of the
         *     minutes from assignment to the first RESOLVED after it (1 decimal) and the count, per group
         *     (groups with no rows omitted, ordered by `group`). `overall` = the same over all rows, or
         *     null when there are none.
         */
        get: operations["response_times_api_civic_analytics_response_times_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/civic/analytics/crew-ratings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Average citizen ratings per crew
         * @description MANAGER. Ratings with `created_at` in `[from, to)`, joined to their work order's crew:
         *     average speed and quality (2 decimals) and the count per crew, ordered by `crew_id`.
         *     `overall` = the same over all rows, or null when there are none.
         */
        get: operations["crew_ratings_api_civic_analytics_crew_ratings_get"];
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
        /** AssignmentIn */
        AssignmentIn: {
            /** Crew Id */
            crew_id: number;
        };
        /** CaptureLocationIn */
        CaptureLocationIn: {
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
            /**
             * Accuracy M
             * @example 8
             */
            accuracy_m: number;
        };
        /** CategoryIn */
        CategoryIn: {
            /**
             * Code
             * @description Trimmed; set on create and never changed (clients key i18n on it).
             * @example PARKS_MAINT
             */
            code: string;
            /**
             * Name
             * @description Trimmed.
             */
            name: string;
            /** Department Id */
            department_id: number;
            /**
             * Sla Hours
             * @example 72
             */
            sla_hours: number;
            /**
             * Sort Order
             * @description Default: the largest + 1.
             */
            sort_order?: number | null;
        };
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
            /**
             * Sort Order
             * @default 0
             */
            sort_order: number;
            /**
             * Is Active
             * @default true
             */
            is_active: boolean;
        };
        /** CategoryPatchIn */
        CategoryPatchIn: {
            /** Name */
            name?: string | null;
            /** Department Id */
            department_id?: number | null;
            /** Sla Hours */
            sla_hours?: number | null;
            /** Sort Order */
            sort_order?: number | null;
            /** Is Active */
            is_active?: boolean | null;
        };
        /**
         * CompletionIn
         * @description FR-10 proof. The key format and ``captured_at`` window are checked by the use case in
         *     the order of architecture.md §20.3.
         */
        CompletionIn: {
            /**
             * Media Key
             * @example uploads/<sub>/<uuid>.jpg
             */
            media_key: string;
            capture_location: components["schemas"]["CaptureLocationIn"];
            /**
             * Captured At
             * Format: date-time
             * @description Shutter time, UTC ISO 8601 with Z.
             */
            captured_at: string;
        };
        /** ConfirmationIn */
        ConfirmationIn: {
            /**
             * Speed Rating
             * @example 5
             */
            speed_rating: number;
            /**
             * Quality Rating
             * @example 4
             */
            quality_rating: number;
            /**
             * Comment
             * @description Trimmed; empty becomes null.
             */
            comment?: string | null;
        };
        /** CrewIn */
        CrewIn: {
            /**
             * Name
             * @description Trimmed.
             */
            name: string;
            /** Zone Id */
            zone_id: number;
            /** Department Id */
            department_id: number;
        };
        /** CrewMemberIn */
        CrewMemberIn: {
            /**
             * User Id
             * Format: uuid
             * @description A WORKER staff user from `GET /api/identity/staff`.
             */
            user_id: string;
            /**
             * Display Name
             * @description Snapshot of the staff `full_name`; trimmed.
             */
            display_name: string;
            /**
             * Is Lead
             * @description New member: default false. Existing: unchanged when left out.
             */
            is_lead?: boolean | null;
        };
        /** CrewMemberOut */
        CrewMemberOut: {
            /** Crew Id */
            crew_id: number;
            /**
             * User Id
             * Format: uuid
             */
            user_id: string;
            /** Display Name */
            display_name: string;
            /** Is Lead */
            is_lead: boolean;
            /**
             * Joined At
             * Format: date-time
             */
            joined_at: string;
        };
        /** CrewOut */
        CrewOut: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /** Zone Id */
            zone_id: number;
            /** Department Id */
            department_id: number;
            /** Is Active */
            is_active: boolean;
        };
        /** CrewPatchIn */
        CrewPatchIn: {
            /** Name */
            name?: string | null;
            /** Zone Id */
            zone_id?: number | null;
            /** Department Id */
            department_id?: number | null;
            /** Is Active */
            is_active?: boolean | null;
        };
        /** CrewRatingsOut */
        CrewRatingsOut: {
            /** Rows */
            rows: components["schemas"]["RatingRowOut"][];
            overall: components["schemas"]["RatingStatsOut"] | null;
        };
        /**
         * Decision
         * @description The manager's choice in ``POST /disputes/{id}/decision``.
         * @enum {string}
         */
        Decision: "ACCEPT" | "REJECT";
        /** DecisionIn */
        DecisionIn: {
            decision: components["schemas"]["Decision"];
            /**
             * Reason
             * @description Trimmed.
             */
            reason: string;
        };
        /** DepartmentIn */
        DepartmentIn: {
            /**
             * Code
             * @description Trimmed; set on create and never changed (clients key i18n on it).
             * @example PARKS_MAINT
             */
            code: string;
            /**
             * Name
             * @description Trimmed.
             */
            name: string;
        };
        /** DepartmentOut */
        DepartmentOut: {
            /** Id */
            id: number;
            /** Code */
            code: string;
            /** Name */
            name: string;
            /** Is Active */
            is_active: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** DepartmentPatchIn */
        DepartmentPatchIn: {
            /** Name */
            name?: string | null;
            /** Is Active */
            is_active?: boolean | null;
        };
        /** DisputeIn */
        DisputeIn: {
            /**
             * Reason
             * @description Trimmed.
             */
            reason: string;
            /**
             * Media Key
             * @description `uploads/{your sub}/{uuid}.jpg` from `POST /media/upload-urls` (`media_type: DISPUTE`).
             * @example uploads/<sub>/<uuid>.jpg
             */
            media_key: string;
        };
        /** DisputeItem */
        DisputeItem: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Ticket Id
             * Format: uuid
             */
            ticket_id: string;
            /**
             * Work Order Id
             * Format: uuid
             */
            work_order_id: string;
            status: components["schemas"]["DisputeStatus"];
            /** Reason */
            reason: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Decided At */
            decided_at: string | null;
            /** Decision Reason */
            decision_reason: string | null;
            /** Crew Id */
            crew_id: number;
            ticket: components["schemas"]["DisputeTicketOut"];
            photos: components["schemas"]["DisputePhotosOut"];
        };
        /** DisputeOut */
        DisputeOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Ticket Id
             * Format: uuid
             */
            ticket_id: string;
            /**
             * Work Order Id
             * Format: uuid
             */
            work_order_id: string;
            status: components["schemas"]["DisputeStatus"];
            /** Reason */
            reason: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Decided At */
            decided_at: string | null;
            /** Decision Reason */
            decision_reason: string | null;
        };
        /** DisputePage */
        DisputePage: {
            /**
             * Next Cursor
             * @description Opaque cursor of the next page; null on the last page.
             */
            next_cursor: string | null;
            /** Items */
            items: components["schemas"]["DisputeItem"][];
        };
        /** DisputePhotosOut */
        DisputePhotosOut: {
            /**
             * Before
             * @description The ticket's INITIAL photos.
             */
            before: components["schemas"]["PhotoOut"][];
            /**
             * After
             * @description The resolving work order's COMPLETION photo.
             */
            after: components["schemas"]["PhotoOut"][];
            /** @description The citizen's dispute photo. */
            dispute: components["schemas"]["PhotoOut"] | null;
        };
        /**
         * DisputeStatus
         * @enum {string}
         */
        DisputeStatus: "OPEN" | "ACCEPTED" | "REJECTED";
        /** DisputeTicketOut */
        DisputeTicketOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Category Id */
            category_id: number;
            status: components["schemas"]["TicketStatus"];
            severity: components["schemas"]["Severity"];
            location: components["schemas"]["LatLng"];
            /** Landmark Text */
            landmark_text: string | null;
            /** Zone Id */
            zone_id: number | null;
            /** Upvote Count */
            upvote_count: number;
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
        /**
         * GroupBy
         * @enum {string}
         */
        GroupBy: "crew" | "category";
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** HeatFeature */
        HeatFeature: {
            /**
             * Type
             * @default Feature
             * @constant
             */
            type: "Feature";
            geometry: components["schemas"]["PointGeometry"];
            properties: components["schemas"]["HeatProperties"];
        };
        /** HeatProperties */
        HeatProperties: {
            /**
             * Category Id
             * @description The `category_id` filter, or null when the cells sum every category.
             */
            category_id: number | null;
            /** Open Count */
            open_count: number;
        };
        /** HeatmapOut */
        HeatmapOut: {
            /**
             * Type
             * @default FeatureCollection
             * @constant
             */
            type: "FeatureCollection";
            /**
             * Features
             * @description At most 5 000, largest `open_count` first.
             */
            features: components["schemas"]["HeatFeature"][];
            /**
             * Cell Size Deg
             * @default 0.002
             * @example 0.002
             */
            cell_size_deg: number;
            /**
             * Source
             * @description `view`: open now (materialized view, up to 5 min old). `live`: open now and reported in `[from, to)`.
             * @enum {string}
             */
            source: "view" | "live";
            /**
             * Truncated
             * @description True when more than 5 000 cells matched.
             */
            truncated: boolean;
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
        /** PointGeometry */
        PointGeometry: {
            /**
             * Type
             * @default Point
             * @constant
             */
            type: "Point";
            /**
             * Coordinates
             * @description [lng, lat] of the grid point of the cell (6 decimals).
             */
            coordinates: number[];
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
        /** RatingRowOut */
        RatingRowOut: {
            /** Crew Id */
            crew_id: number;
            /** Avg Speed */
            avg_speed: number;
            /** Avg Quality */
            avg_quality: number;
            /** Count */
            count: number;
        };
        /** RatingStatsOut */
        RatingStatsOut: {
            /** Avg Speed */
            avg_speed: number;
            /** Avg Quality */
            avg_quality: number;
            /** Count */
            count: number;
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
        /** RejectIn */
        RejectIn: {
            /** Reason */
            reason: string;
        };
        /** ResponseTimesOut */
        ResponseTimesOut: {
            /** Rows */
            rows: components["schemas"]["TimeRowOut"][];
            overall: components["schemas"]["TimeStatsOut"] | null;
        };
        /**
         * Severity
         * @enum {string}
         */
        Severity: "LOW" | "MEDIUM" | "HIGH";
        /** StatusActionIn */
        StatusActionIn: {
            /**
             * Action
             * @enum {string}
             */
            action: "START_TRAVEL" | "START_WORK";
        };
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
            /** @description P5-01: ACTIVE work order, else the latest one; null when the ticket has none. Always present in responses. */
            work_order?: components["schemas"]["TicketWorkOrderOut"] | null;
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
        /**
         * TicketWorkOrderOut
         * @description The ticket's ``ACTIVE`` work order, else its latest one (§20.3).
         */
        TicketWorkOrderOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Crew Id */
            crew_id: number;
            status: components["schemas"]["WorkOrderStatus"];
            /**
             * Assigned At
             * Format: date-time
             */
            assigned_at: string;
            /** Completed At */
            completed_at: string | null;
        };
        /** TimeRowOut */
        TimeRowOut: {
            /**
             * Group
             * @description Crew id or category id (per `group_by`).
             */
            group: number;
            /** P50 Minutes */
            p50_minutes: number;
            /** P90 Minutes */
            p90_minutes: number;
            /** Count */
            count: number;
        };
        /** TimeStatsOut */
        TimeStatsOut: {
            /** P50 Minutes */
            p50_minutes: number;
            /** P90 Minutes */
            p90_minutes: number;
            /** Count */
            count: number;
        };
        /** TriageIn */
        TriageIn: {
            severity: components["schemas"]["Severity"];
            /** Note */
            note?: string | null;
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
        /** WorkOrderItem */
        WorkOrderItem: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Ticket Id
             * Format: uuid
             */
            ticket_id: string;
            /** Crew Id */
            crew_id: number;
            status: components["schemas"]["WorkOrderStatus"];
            ticket_status: components["schemas"]["TicketStatus"];
            /**
             * Assigned At
             * Format: date-time
             */
            assigned_at: string;
            /** Completed At */
            completed_at: string | null;
            /** Category Id */
            category_id: number;
            severity: components["schemas"]["Severity"];
            location: components["schemas"]["LatLng"];
            /** Landmark Text */
            landmark_text: string | null;
            /**
             * Distance M
             * @description Metres from the given position, rounded to 0.1; null without lat/lng.
             */
            distance_m: number | null;
        };
        /** WorkOrderOut */
        WorkOrderOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Ticket Id
             * Format: uuid
             */
            ticket_id: string;
            /** Crew Id */
            crew_id: number;
            status: components["schemas"]["WorkOrderStatus"];
            ticket_status: components["schemas"]["TicketStatus"];
            /**
             * Assigned At
             * Format: date-time
             */
            assigned_at: string;
            /** Completed At */
            completed_at: string | null;
        };
        /** WorkOrderPage */
        WorkOrderPage: {
            /** Items */
            items: components["schemas"]["WorkOrderItem"][];
        };
        /**
         * WorkOrderStatus
         * @enum {string}
         */
        WorkOrderStatus: "ACTIVE" | "COMPLETED" | "CANCELLED";
        /** ZoneIn */
        ZoneIn: {
            /**
             * Name
             * @description Trimmed.
             */
            name: string;
            /**
             * Boundary
             * @description GeoJSON Polygon with exactly one closed ring of 4-500 [lng, lat] positions; must be valid (no self-intersection) with an area > 0, else `422 INVALID_GEOMETRY`.
             * @example {
             *       "coordinates": [
             *         [
             *           [
             *             31.2,
             *             30
             *           ],
             *           [
             *             31.21,
             *             30
             *           ],
             *           [
             *             31.21,
             *             30.01
             *           ],
             *           [
             *             31.2,
             *             30.01
             *           ],
             *           [
             *             31.2,
             *             30
             *           ]
             *         ]
             *       ],
             *       "type": "Polygon"
             *     }
             */
            boundary: {
                [key: string]: unknown;
            };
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
        /** ZonePatchIn */
        ZonePatchIn: {
            /** Name */
            name?: string | null;
            /** Boundary */
            boundary?: {
                [key: string]: unknown;
            } | null;
            /** Is Active */
            is_active?: boolean | null;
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
            query?: {
                /** @description MANAGER only: every category, read from PostgreSQL (not the cache). */
                include_inactive?: boolean;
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
    create_category_api_civic_categories_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CategoryIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CategoryOut"];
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
            /** @description Conflict */
            409: {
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
    update_category_api_civic_categories__category_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                category_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CategoryPatchIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CategoryOut"];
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
    departments_api_civic_departments_get: {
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
                    "application/json": components["schemas"]["DepartmentOut"][];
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
    create_department_api_civic_departments_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DepartmentIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DepartmentOut"];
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
            /** @description Conflict */
            409: {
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
    update_department_api_civic_departments__department_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                department_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DepartmentPatchIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DepartmentOut"];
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
    create_zone_api_civic_zones_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ZoneIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ZoneOut"];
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
    update_zone_api_civic_zones__zone_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                zone_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ZonePatchIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ZoneOut"];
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
    crews_api_civic_crews_get: {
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
                    "application/json": components["schemas"]["CrewOut"][];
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
    create_crew_api_civic_crews_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CrewIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CrewOut"];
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
    update_crew_api_civic_crews__crew_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                crew_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CrewPatchIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CrewOut"];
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
    members_api_civic_crews__crew_id__members_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                crew_id: number;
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
                    "application/json": components["schemas"]["CrewMemberOut"][];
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
    put_member_api_civic_crews__crew_id__members_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                crew_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CrewMemberIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CrewMemberOut"];
                };
            };
            /** @description Member added */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CrewMemberOut"];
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
    remove_member_api_civic_crews__crew_id__members__user_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                crew_id: number;
                user_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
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
    triage_api_civic_tickets__ticket_id__triage_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                ticket_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TriageIn"];
            };
        };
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
            /** @description Conflict */
            409: {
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
    reject_api_civic_tickets__ticket_id__reject_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                ticket_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RejectIn"];
            };
        };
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
            /** @description Conflict */
            409: {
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
    assign_api_civic_tickets__ticket_id__assignments_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                ticket_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AssignmentIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkOrderOut"];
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
            /** @description Conflict */
            409: {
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
    my_work_orders_api_civic_work_orders_mine_get: {
        parameters: {
            query?: {
                lat?: number | null;
                lng?: number | null;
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
                    "application/json": components["schemas"]["WorkOrderPage"];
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
    change_status_api_civic_work_orders__work_order_id__status_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                work_order_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StatusActionIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkOrderOut"];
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
            /** @description Conflict */
            409: {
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
    complete_api_civic_work_orders__work_order_id__completion_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                work_order_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CompletionIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkOrderOut"];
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
            /** @description Conflict */
            409: {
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
    confirm_api_civic_tickets__ticket_id__confirmation_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                ticket_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConfirmationIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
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
            /** @description Conflict */
            409: {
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
    dispute_api_civic_tickets__ticket_id__disputes_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                ticket_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DisputeIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DisputeOut"];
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
            /** @description Conflict */
            409: {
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
    list_disputes_api_civic_disputes_get: {
        parameters: {
            query?: {
                status?: components["schemas"]["DisputeStatus"];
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
                    "application/json": components["schemas"]["DisputePage"];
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
    decide_api_civic_disputes__dispute_id__decision_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dispute_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DecisionIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DisputeOut"];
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
            /** @description Conflict */
            409: {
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
    heatmap_api_civic_analytics_heatmap_get: {
        parameters: {
            query?: {
                /** @description Window start (inclusive), with an offset or Z. */
                from?: string | null;
                /** @description Window end (exclusive), with an offset or Z. Default: now. */
                to?: string | null;
                /** @description One category; unknown → empty collection. */
                category_id?: number | null;
                /** @description `min_lng,min_lat,max_lng,max_lat`. */
                bbox?: string | null;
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
                    "application/json": components["schemas"]["HeatmapOut"];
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
    response_times_api_civic_analytics_response_times_get: {
        parameters: {
            query: {
                /** @description `crew` or `category`. */
                group_by: components["schemas"]["GroupBy"];
                /** @description Window start (inclusive), with an offset or Z. */
                from?: string | null;
                /** @description Window end (exclusive), with an offset or Z. Default: now. */
                to?: string | null;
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
                    "application/json": components["schemas"]["ResponseTimesOut"];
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
    crew_ratings_api_civic_analytics_crew_ratings_get: {
        parameters: {
            query?: {
                /** @description Window start (inclusive), with an offset or Z. */
                from?: string | null;
                /** @description Window end (exclusive), with an offset or Z. Default: now. */
                to?: string | null;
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
                    "application/json": components["schemas"]["CrewRatingsOut"];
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
}
