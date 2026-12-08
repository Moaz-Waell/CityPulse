/* GENERATED FILE — do not edit. Source: docs/api/openapi-emergency.json. Run `npm run gen:api`. */
export interface paths {
    "/api/emergency/sos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Send an SOS (receipt < 500 ms; FR-06, QA 5.1)
         * @description CITIZEN with **any** `kyc_status` (D6-3). `201` new alert, or the first `201` body again
         *     for the same key + body. `200` = the citizen already has an active alert (re-attach).
         *     Errors: 413 `SOS_PAYLOAD_TOO_LARGE` (> 10 240 bytes), 422 `VALIDATION_FAILED`,
         *     422 `IDEMPOTENCY_KEY_REUSED`, 503 `SOS_UNAVAILABLE` (retryable, `Retry-After: 5`) → show the
         *     direct-dial screen (122 Police, 123 Ambulance, 180 Fire).
         */
        post: operations["submit_sos_api_emergency_sos_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/{id}/audio-url": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Presigned upload URL for the panic audio clip (C-07)
         * @description CITIZEN, reporter only (403 `NOT_ALERT_OWNER`). Final alert → 409 `ALERT_FINAL`.
         *     `PUT` the clip to `url` within 15 min with exactly `headers`, then call `POST /{id}/audio`.
         */
        post: operations["audio_url_api_emergency__id__audio_url_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/{id}/audio": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Attach the uploaded panic audio clip (emits AUDIO_ATTACHED)
         * @description CITIZEN, reporter only (403 `NOT_ALERT_OWNER`). `key` must be the issued key (else 422).
         *     Allowed on a final alert. Nobody checks the object (D7-3).
         */
        post: operations["attach_audio_api_emergency__id__audio_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/mine/active": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * My active alert (re-attach after an app restart)
         * @description CITIZEN. `200 {alert, track_url}` or `204` when there is no active alert.
         */
        get: operations["mine_active_api_emergency_mine_active_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/active": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Every active alert, newest first (console start and reconnect)
         * @description DISPATCHER. From Redis: `last_position` is the newest trail point, `signal_lost` from the
         *     alert, `call` = the current call or `null`. Then follow `/ws/emergency/console`.
         */
        get: operations["active_api_emergency_active_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/history": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Archived alerts, newest first (History Reader)
         * @description DISPATCHER, MANAGER. `created_at` window of at most 90 days. A bad cursor or window →
         *     422 `VALIDATION_FAILED`. From PostgreSQL (the archive may lag a second).
         */
        get: operations["history_api_emergency_history_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/{id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * One alert with its status history, calls and audio
         * @description DISPATCHER, MANAGER. `alert` from Redis while live, else PostgreSQL; `history` and `calls`
         *     from PostgreSQL; `audio_url` = presigned GET (15 min) or `null`. Unknown → 404.
         */
        get: operations["detail_api_emergency__id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/{id}/acknowledge": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Acknowledge (and classify) a new alert
         * @description DISPATCHER; becomes the handler. RECEIVED → ACKNOWLEDGED. An UNCLASSIFIED alert needs a
         *     `branch` (422). 409 `ALREADY_HANDLED_BY_OTHER` / `EMERGENCY_INVALID_TRANSITION`.
         */
        post: operations["acknowledge_api_emergency__id__acknowledge_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/{id}/dispatch": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Help is on the way
         * @description DISPATCHER, handler only (403 `NOT_HANDLER`). ACKNOWLEDGED → DISPATCHED.
         */
        post: operations["dispatch_api_emergency__id__dispatch_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/{id}/on-scene": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Responders reached the scene
         * @description DISPATCHER, handler only (403 `NOT_HANDLER`). DISPATCHED → ON_SCENE.
         */
        post: operations["on_scene_api_emergency__id__on_scene_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/{id}/close": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Close the alert
         * @description DISPATCHER, handler only (403 `NOT_HANDLER`). ON_SCENE → CLOSED (final: tracking stops).
         */
        post: operations["close_api_emergency__id__close_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/{id}/false-alarm": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Mark the alert as a false alarm
         * @description DISPATCHER. RECEIVED (any dispatcher, who becomes the handler) or ACKNOWLEDGED (handler
         *     only) → FALSE_ALARM. `reason` required, 1 to 500 chars (else 422).
         */
        post: operations["false_alarm_api_emergency__id__false_alarm_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/{id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cancel my SOS before dispatch
         * @description CITIZEN, reporter only (403 `NOT_ALERT_OWNER`). RECEIVED or ACKNOWLEDGED → CANCELLED,
         *     else 409 `EMERGENCY_INVALID_TRANSITION`.
         */
        post: operations["cancel_api_emergency__id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/emergency/{id}/call": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start an in-app voice call with the reporter (FR-13, ADR-011)
         * @description DISPATCHER. Unknown alert → 404 `EMERGENCY_NOT_FOUND`; final → 409 `ALERT_FINAL`; a call
         *     QUEUED/RINGING/IN_PROGRESS → 409 `CALL_IN_PROGRESS`. Then send `call.offer` on
         *     `/ws/emergency/console`; the status arrives as `call.updated` frames.
         */
        post: operations["start_call_api_emergency__id__call_post"];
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
        /**
         * AcknowledgeIn
         * @description An UNCLASSIFIED alert must get a `branch`; `sub_type` must fit the resulting branch.
         */
        AcknowledgeIn: {
            branch?: components["schemas"]["Branch"] | null;
            /** Sub Type */
            sub_type?: string | null;
            priority?: components["schemas"]["Priority"] | null;
        };
        /** ActiveAlertOut */
        ActiveAlertOut: {
            alert: components["schemas"]["AlertViewOut"];
            last_position: components["schemas"]["PositionOut"] | null;
            /** Signal Lost */
            signal_lost: boolean;
            call: components["schemas"]["CallOut"] | null;
        };
        /** AlertDetailOut */
        AlertDetailOut: {
            alert: components["schemas"]["AlertViewOut"];
            /** History */
            history: components["schemas"]["HistoryEntryOut"][];
            /** Calls */
            calls: components["schemas"]["CallRecordOut"][];
            /**
             * Audio Url
             * @description Presigned GET (15 min), or `null`.
             */
            audio_url: string | null;
        };
        /** AlertPageOut */
        AlertPageOut: {
            /** Items */
            items: components["schemas"]["AlertViewOut"][];
            /** Next Cursor */
            next_cursor: string | null;
        };
        /**
         * AlertStatus
         * @description SAD Table 1.4.
         * @enum {string}
         */
        AlertStatus: "RECEIVED" | "ACKNOWLEDGED" | "DISPATCHED" | "ON_SCENE" | "CLOSED" | "CANCELLED" | "FALSE_ALARM";
        /** AlertViewOut */
        AlertViewOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            branch: components["schemas"]["Branch"];
            /** Sub Type */
            sub_type: string | null;
            priority: components["schemas"]["Priority"];
            status: components["schemas"]["AlertStatus"];
            location: components["schemas"]["LatLng"];
            /**
             * Accuracy M
             * @description `null` once only the archive has the alert.
             */
            accuracy_m: number | null;
            /** Reporter Kyc Status */
            reporter_kyc_status: string;
            /** Handled By */
            handled_by: string | null;
            /** Audio Available */
            audio_available: boolean;
            /**
             * Seq
             * @description Last archive event seq; apply `alert.updated` only if newer.
             */
            seq: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Acknowledged At */
            acknowledged_at: string | null;
            /** Dispatched At */
            dispatched_at: string | null;
            /** On Scene At */
            on_scene_at: string | null;
            /** Closed At */
            closed_at: string | null;
        };
        /** AudioAttachIn */
        AudioAttachIn: {
            /**
             * Key
             * @example sos/0b6e…/audio.m4a
             */
            key: string;
        };
        /**
         * AudioUploadOut
         * @description Presigned ``PUT`` (15 min). Send exactly `headers`, without an `Authorization` header.
         */
        AudioUploadOut: {
            /**
             * Key
             * @example sos/0b6e…/audio.m4a
             */
            key: string;
            /** Url */
            url: string;
            /**
             * Method
             * @example PUT
             */
            method: string;
            /**
             * Headers
             * @example {
             *       "Content-Type": "audio/mp4"
             *     }
             */
            headers: {
                [key: string]: string;
            };
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
        };
        /**
         * Branch
         * @enum {string}
         */
        Branch: "POLICE" | "AMBULANCE" | "FIRE" | "UNCLASSIFIED";
        /** CallOut */
        CallOut: {
            /** Call Id */
            call_id: string;
            /** Status */
            status: string;
        };
        /** CallRecordOut */
        CallRecordOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Status */
            status: string;
            /**
             * Requested At
             * Format: date-time
             */
            requested_at: string;
            /** Answered At */
            answered_at: string | null;
            /** Ended At */
            ended_at: string | null;
            /** Duration Sec */
            duration_sec: number | null;
        };
        /** CallStartedOut */
        CallStartedOut: {
            /**
             * Call Id
             * @description Id of the new call (UUID); every `call.*` frame carries it.
             */
            call_id: string;
            /**
             * Status
             * @description Always `QUEUED`.
             * @example QUEUED
             */
            status: string;
            /**
             * Ice Servers
             * @description `RTCPeerConnection` `iceServers` (`WEBRTC_ICE_SERVERS`).
             * @example [
             *       {
             *         "urls": "stun:stun.l.google.com:19302"
             *       }
             *     ]
             */
            ice_servers: {
                [key: string]: unknown;
            }[];
        };
        /** CancelIn */
        CancelIn: {
            /** Reason */
            reason?: string | null;
        };
        /** FalseAlarmIn */
        FalseAlarmIn: {
            /** Reason */
            reason: string;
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
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** HistoryEntryOut */
        HistoryEntryOut: {
            from_status: components["schemas"]["AlertStatus"] | null;
            to_status: components["schemas"]["AlertStatus"];
            /** Actor Id */
            actor_id: string | null;
            /**
             * Changed At
             * Format: date-time
             */
            changed_at: string;
        };
        /** LatLng */
        LatLng: {
            /** Lat */
            lat: number;
            /** Lng */
            lng: number;
        };
        /**
         * LocationIn
         * @description An SOS is never refused for being outside Egypt or for a mock location (§19.4).
         */
        LocationIn: {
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
        /** MineActiveOut */
        MineActiveOut: {
            alert: components["schemas"]["AlertViewOut"];
            /** Track Url */
            track_url: string;
        };
        /** NoteIn */
        NoteIn: {
            /** Note */
            note?: string | null;
        };
        /** PositionOut */
        PositionOut: {
            /** Lat */
            lat: number;
            /** Lng */
            lng: number;
            /** Acc */
            acc: number | null;
            /**
             * Ts
             * Format: date-time
             */
            ts: string;
        };
        /**
         * Priority
         * @enum {string}
         */
        Priority: "P1" | "P2" | "P3";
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
        /**
         * SosIn
         * @description ``POST /sos`` body. Unknown fields are ignored (and stay out of the idempotency hash).
         */
        SosIn: {
            branch: components["schemas"]["Branch"];
            /**
             * Sub Type
             * @description Must belong to `branch`; `null` for UNCLASSIFIED (§19.2).
             * @example HEART_BREATHING
             */
            sub_type?: string | null;
            location: components["schemas"]["LocationIn"];
            /**
             * Client Time
             * Format: date-time
             * @description Device time, ISO 8601 with offset.
             */
            client_time: string;
        };
        /** SosReceiptOut */
        SosReceiptOut: {
            /**
             * Emergency Id
             * Format: uuid
             */
            emergency_id: string;
            status: components["schemas"]["AlertStatus"];
            priority: components["schemas"]["Priority"];
            /**
             * Track Url
             * @example /ws/emergency/0b6e…/track
             */
            track_url: string;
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
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    submit_sos_api_emergency_sos_post: {
        parameters: {
            query?: never;
            header: {
                /** @description UUID, new per SOS attempt and reused on its retries (24 h). */
                "Idempotency-Key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SosIn"];
            };
        };
        responses: {
            /** @description An active alert exists: re-attach to it */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SosReceiptOut"];
                };
            };
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SosReceiptOut"];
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
            /** @description Content Too Large */
            413: {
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
    audio_url_api_emergency__id__audio_url_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Emergency id (UUID). */
                id: string;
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
                    "application/json": components["schemas"]["AudioUploadOut"];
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
    attach_audio_api_emergency__id__audio_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Emergency id (UUID). */
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AudioAttachIn"];
            };
        };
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
    mine_active_api_emergency_mine_active_get: {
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
                    "application/json": components["schemas"]["MineActiveOut"];
                };
            };
            /** @description No active alert */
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
    active_api_emergency_active_get: {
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
                    "application/json": components["schemas"]["ActiveAlertOut"][];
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
    history_api_emergency_history_get: {
        parameters: {
            query?: {
                /** @description Default: `to` minus 7 days */
                from?: string | null;
                /** @description Default: now */
                to?: string | null;
                branch?: components["schemas"]["Branch"] | null;
                status?: components["schemas"]["AlertStatus"] | null;
                limit?: number;
                /** @description `next_cursor` of the previous page */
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
                    "application/json": components["schemas"]["AlertPageOut"];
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
    detail_api_emergency__id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Emergency id (UUID). */
                id: string;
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
                    "application/json": components["schemas"]["AlertDetailOut"];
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
    acknowledge_api_emergency__id__acknowledge_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Emergency id (UUID). */
                id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["AcknowledgeIn"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertViewOut"];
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
    dispatch_api_emergency__id__dispatch_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Emergency id (UUID). */
                id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["NoteIn"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertViewOut"];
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
    on_scene_api_emergency__id__on_scene_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Emergency id (UUID). */
                id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["NoteIn"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertViewOut"];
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
    close_api_emergency__id__close_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Emergency id (UUID). */
                id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["NoteIn"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertViewOut"];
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
    false_alarm_api_emergency__id__false_alarm_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Emergency id (UUID). */
                id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["FalseAlarmIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertViewOut"];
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
    cancel_api_emergency__id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Emergency id (UUID). */
                id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["CancelIn"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AlertViewOut"];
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
    start_call_api_emergency__id__call_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Emergency id (UUID). */
                id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CallStartedOut"];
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
}
