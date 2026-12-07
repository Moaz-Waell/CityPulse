/* GENERATED FILE — do not edit. Source: docs/api/openapi-identity.json. Run `npm run gen:api`. */
export interface paths {
    "/api/identity/otp/request": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Send a one-time code by SMS (sign-up or password reset)
         * @description Public. Queues a 6-digit code (valid 300 s) on `notify.outbound`.
         *
         *     409 `PHONE_ALREADY_REGISTERED` (SIGNUP for a registered phone); 429 `OTP_LIMIT` (a code for
         *     the same phone and purpose in the last 60 s, or 5 codes for the phone in the last hour; see
         *     `Retry-After`). RESET for a phone with no account answers the same 202 and sends nothing.
         */
        post: operations["request_otp_api_identity_otp_request_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/signup": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create a citizen account with a verified phone number
         * @description Public. Role CITIZEN, `kyc_status` UNVERIFIED; returns a session like login.
         *
         *     422 `OTP_INVALID` (unknown/used code, other phone or purpose, wrong code); 410 `OTP_EXPIRED`;
         *     429 `OTP_ATTEMPTS_EXCEEDED` (5 tries used); 422 `VALIDATION_FAILED` (weak password, name);
         *     409 `PHONE_ALREADY_REGISTERED`.
         */
        post: operations["signup_api_identity_signup_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/address/lookup": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Reverse-geocode the home pin (governorate, district, street)
         * @description CITIZEN. Any field may be null. 503 `GEOCODING_UNAVAILABLE` (retryable, `Retry-After`)
         *     when the provider is down or slow: the app then shows the manual fields.
         */
        get: operations["lookup_api_identity_address_lookup_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/me/address": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Save the home address (pin + manual details)
         * @description CITIZEN. `home` inside Egypt; governorate, district, street, building 1-100 characters;
         *     floor and apartment at most 20. Returns the stored object (`GET /me` shows it too).
         */
        put: operations["put_address_api_identity_me_address_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Sign in with phone number and password
         * @description Returns an access token (900 s) and a refresh token (30 days, rotating).
         *
         *     401 `INVALID_CREDENTIALS` for an unknown phone or a wrong password (same response);
         *     403 `ACCOUNT_DISABLED` when the account is disabled.
         */
        post: operations["login_api_identity_auth_login_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/auth/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Rotate the refresh token and get a new access token
         * @description The presented refresh token is revoked and replaced in one transaction.
         *
         *     Presenting an already revoked token again revokes **all** the user's refresh tokens and
         *     returns 401 `TOKEN_REVOKED`. Unknown → 401 `TOKEN_INVALID`; expired → 401 `TOKEN_EXPIRED`;
         *     disabled account → 403 `ACCOUNT_DISABLED`.
         */
        post: operations["refresh_api_identity_auth_refresh_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Revoke a refresh token (idempotent)
         * @description Any signed-in role. Revokes the given refresh token if it belongs to the caller; an
         *     unknown or already revoked token also returns 204.
         */
        post: operations["logout_api_identity_auth_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/auth/password-reset": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Set a new password with a RESET code; signs out every session
         * @description Public. Uses an OTP from `POST /otp/request` with purpose RESET; also how a staff member
         *     created by a manager sets the first password. Revokes all the user's refresh tokens.
         *
         *     422 `OTP_INVALID`; 410 `OTP_EXPIRED`; 429 `OTP_ATTEMPTS_EXCEEDED`; 422 `VALIDATION_FAILED`
         *     (weak password).
         */
        post: operations["password_reset_api_identity_auth_password_reset_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/.well-known/jwks.json": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Public keys for verifying access tokens (JWKS)
         * @description Current public key plus the previous one during a rotation (ADR-008). Other services
         *     fetch this once at startup and cache it.
         */
        get: operations["jwks_api_identity__well_known_jwks_json_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Current user's profile
         * @description Any signed-in role. Role and KYC status come from the database, not the token.
         */
        get: operations["me_api_identity_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/me/devices": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Register this device's FCM token (upsert)
         * @description Any role. A token already registered to another account moves to the caller.
         */
        put: operations["put_device_api_identity_me_devices_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/me/devices/{fcm_token}": {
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
         * Remove one of the caller's device tokens (idempotent)
         * @description Any role. Only the caller's own token is removed; unknown tokens also return 204.
         */
        delete: operations["delete_device_api_identity_me_devices__fcm_token__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/staff": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List staff accounts
         * @description MANAGER. Workers, dispatchers and managers (never citizens), oldest first.
         */
        get: operations["list_staff_api_identity_staff_get"];
        put?: never;
        /**
         * Create a staff account (sets its password through OTP RESET)
         * @description MANAGER. The account has no usable password and `kyc_status` VERIFIED; the staff member
         *     signs in after `POST /otp/request` (RESET) + `POST /auth/password-reset`.
         *     409 `PHONE_ALREADY_REGISTERED`.
         */
        post: operations["create_staff_api_identity_staff_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/staff/{user_id}": {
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
         * Change a staff member's role or active flag
         * @description MANAGER. A role change or a deactivation signs the user out everywhere. 404 for a citizen
         *     or an unknown id; 422 `VALIDATION_FAILED` when a manager changes their own role or
         *     deactivates themselves.
         */
        patch: operations["update_staff_api_identity_staff__user_id__patch"];
        trace?: never;
    };
    "/api/identity/kyc/upload-urls": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start an e-KYC attempt: presigned upload URLs for ID front, ID back and selfie
         * @description Returns a new ``kyc_record_id`` and three 15-minute PUT URLs under
         *     ``kyc-private/{user_id}/{kyc_record_id}/``. Creates no row. 409 ``KYC_ALREADY_VERIFIED`` /
         *     ``KYC_IN_PROGRESS``.
         */
        post: operations["upload_urls_api_identity_kyc_upload_urls_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/kyc": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Submit the uploaded ID and selfie for background verification
         * @description Records the attempt as PENDING and queues ``kyc.verify``; the object keys are rebuilt from
         *     the token's ``sub``. 403 ``KYC_KEY_NOT_OWNED``, 409 ``KYC_IN_PROGRESS`` /
         *     ``KYC_ALREADY_VERIFIED``, 422 ``VALIDATION_FAILED``, 503 ``SERVICE_UNAVAILABLE`` (retryable,
         *     nothing saved).
         */
        post: operations["submit_api_identity_kyc_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/identity/kyc/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * The caller's e-KYC status (poll after submitting)
         * @description ``rejection_code`` only when ``status`` is REJECTED. After VERIFIED the app refreshes its
         *     tokens to get the new ``kyc_status`` claim (D7-2).
         */
        get: operations["kyc_status_api_identity_kyc_status_get"];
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
        /** AddressLookupResponse */
        AddressLookupResponse: {
            /** Governorate */
            governorate: string | null;
            /** District */
            district: string | null;
            /** Street */
            street: string | null;
        };
        /** AddressResponse */
        AddressResponse: {
            address: components["schemas"]["AddressView"];
        };
        /** AddressView */
        AddressView: {
            home: components["schemas"]["Coordinates"];
            /** Governorate */
            governorate: string;
            /** District */
            district: string;
            /** Street */
            street: string;
            /** Building */
            building: string;
            /** Floor */
            floor?: string | null;
            /** Apartment */
            apartment?: string | null;
        };
        /** Coordinates */
        Coordinates: {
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
        /** DeviceRequest */
        DeviceRequest: {
            /**
             * Fcm Token
             * @description FCM registration token.
             */
            fcm_token: string;
            /**
             * Platform
             * @enum {string}
             */
            platform: "ANDROID" | "IOS";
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
        /** HomeAddressRequest */
        HomeAddressRequest: {
            /** @description The pin; must be inside Egypt. */
            home: components["schemas"]["Coordinates"];
            /** Governorate */
            governorate: string;
            /** District */
            district: string;
            /** Street */
            street: string;
            /** Building */
            building: string;
            /** Floor */
            floor?: string | null;
            /** Apartment */
            apartment?: string | null;
        };
        /** Jwk */
        Jwk: {
            /**
             * Kty
             * @constant
             */
            kty: "RSA";
            /** N */
            n: string;
            /** E */
            e: string;
            /**
             * Kid
             * @description RFC 7638 SHA-256 thumbprint of the key.
             */
            kid: string;
            /**
             * Alg
             * @constant
             */
            alg: "RS256";
            /**
             * Use
             * @constant
             */
            use: "sig";
        };
        /** JwksResponse */
        JwksResponse: {
            /**
             * Keys
             * @description Current public key, then the previous one (if any).
             */
            keys: components["schemas"]["Jwk"][];
        };
        /** KycStatusResponse */
        KycStatusResponse: {
            /**
             * Status
             * @enum {string}
             */
            status: "UNVERIFIED" | "PENDING" | "VERIFIED" | "REJECTED";
            /**
             * Rejection Code
             * @description Only when status is REJECTED (SAD Table 4.11)
             */
            rejection_code?: ("UPLOAD_MISSING" | "LIVENESS_FAILED" | "ID_UNREADABLE" | "FACE_MISMATCH" | "DUPLICATE_IDENTITY") | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** KycSubmitRequest */
        KycSubmitRequest: {
            /**
             * Kyc Record Id
             * Format: uuid
             * @description The id returned by POST /kyc/upload-urls
             */
            kyc_record_id: string;
            liveness: components["schemas"]["LivenessIn"];
        };
        /** KycSubmitResponse */
        KycSubmitResponse: {
            /**
             * Kyc Record Id
             * Format: uuid
             */
            kyc_record_id: string;
            /**
             * Status
             * @constant
             */
            status: "PENDING";
        };
        /** KycUploadUrlsResponse */
        KycUploadUrlsResponse: {
            /**
             * Kyc Record Id
             * Format: uuid
             */
            kyc_record_id: string;
            uploads: components["schemas"]["KycUploads"];
        };
        /** KycUploads */
        KycUploads: {
            id_front: components["schemas"]["PresignedUploadOut"];
            id_back: components["schemas"]["PresignedUploadOut"];
            selfie: components["schemas"]["PresignedUploadOut"];
        };
        /** LivenessIn */
        LivenessIn: {
            /**
             * Challenge
             * @constant
             */
            challenge: "BLINK";
            /**
             * Completed At
             * Format: date-time
             * @description UTC time the blink challenge was completed
             */
            completed_at: string;
        };
        /** LoginRequest */
        LoginRequest: {
            /**
             * Phone Number
             * @description Egyptian mobile number; 01xxxxxxxxx or +201xxxxxxxxx (normalised to E.164).
             * @example +201000000001
             */
            phone_number: string;
            /** Password */
            password: string;
        };
        /** LoginResponse */
        LoginResponse: {
            /**
             * Access Token
             * @description RS256 JWT, valid `expires_in` seconds.
             */
            access_token: string;
            /**
             * Refresh Token
             * @description Opaque, 30 days, single use (rotated on refresh).
             */
            refresh_token: string;
            /**
             * Expires In
             * @description Access-token lifetime in seconds (900).
             * @example 900
             */
            expires_in: number;
            user: components["schemas"]["UserSummary"];
        };
        /** LogoutRequest */
        LogoutRequest: {
            /** Refresh Token */
            refresh_token: string;
        };
        /** MeResponse */
        MeResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Full Name */
            full_name: string;
            /**
             * Role
             * @enum {string}
             */
            role: "CITIZEN" | "DISPATCHER" | "WORKER" | "MANAGER";
            /**
             * Kyc Status
             * @enum {string}
             */
            kyc_status: "UNVERIFIED" | "PENDING" | "VERIFIED" | "REJECTED";
            /** @description Home address; null until the citizen sets it. */
            address?: components["schemas"]["AddressView"] | null;
        };
        /** OtpRequest */
        OtpRequest: {
            /**
             * Phone Number
             * @description Egyptian mobile number; 01xxxxxxxxx or +201xxxxxxxxx (normalised to E.164).
             * @example +201000000099
             */
            phone_number: string;
            /**
             * Purpose
             * @description SIGNUP for a new account, RESET for a forgotten (or first staff) password.
             * @enum {string}
             */
            purpose: "SIGNUP" | "RESET";
        };
        /** OtpRequestResponse */
        OtpRequestResponse: {
            /**
             * Otp Id
             * Format: uuid
             */
            otp_id: string;
            /**
             * Expires In
             * @description Seconds the code is valid.
             * @example 300
             */
            expires_in: number;
            /**
             * Resend After
             * @description Seconds before a new code may be asked.
             * @example 60
             */
            resend_after: number;
        };
        /** PasswordResetRequest */
        PasswordResetRequest: {
            /**
             * Otp Id
             * Format: uuid
             */
            otp_id: string;
            /**
             * Code
             * @description The 6-digit code from the SMS.
             */
            code: string;
            /**
             * New Password
             * @description 8-128 characters with at least one letter and one digit.
             */
            new_password: string;
        };
        /** PresignedUploadOut */
        PresignedUploadOut: {
            /**
             * Url
             * @description Presigned PUT URL, valid 15 minutes. Send no Authorization.
             */
            url: string;
            /**
             * Key
             * @description Object key in kyc-private: {user_id}/{kyc_record_id}/<doc>.jpg
             */
            key: string;
            /**
             * Method
             * @constant
             */
            method: "PUT";
            /**
             * Headers
             * @description Send exactly these headers with the PUT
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
        /** RefreshRequest */
        RefreshRequest: {
            /** Refresh Token */
            refresh_token: string;
        };
        /** SignupRequest */
        SignupRequest: {
            /**
             * Otp Id
             * Format: uuid
             */
            otp_id: string;
            /**
             * Code
             * @description The 6-digit code from the SMS.
             */
            code: string;
            /**
             * Full Name
             * @description 2-100 characters, trimmed.
             */
            full_name: string;
            /**
             * Phone Number
             * @description Egyptian mobile number; 01xxxxxxxxx or +201xxxxxxxxx (normalised to E.164).
             * @example +201000000099
             */
            phone_number: string;
            /**
             * Password
             * @description 8-128 characters with at least one letter and one digit.
             */
            password: string;
        };
        /** SignupResponse */
        SignupResponse: {
            user: components["schemas"]["UserSummary"];
            /**
             * Access Token
             * @description RS256 JWT, valid 900 s.
             */
            access_token: string;
            /**
             * Refresh Token
             * @description Opaque, 30 days, single use (rotated on refresh).
             */
            refresh_token: string;
        };
        /** StaffCreateRequest */
        StaffCreateRequest: {
            /**
             * Full Name
             * @description 2-100 characters, trimmed.
             */
            full_name: string;
            /**
             * Phone Number
             * @description 01xxxxxxxxx or +201xxxxxxxxx.
             */
            phone_number: string;
            /**
             * Role
             * @enum {string}
             */
            role: "WORKER" | "DISPATCHER" | "MANAGER";
        };
        /** StaffListResponse */
        StaffListResponse: {
            /** Items */
            items: components["schemas"]["StaffMemberView"][];
            /**
             * Next Cursor
             * @description Pass as ?cursor= for the next page; null at end.
             */
            next_cursor: string | null;
        };
        /** StaffMemberView */
        StaffMemberView: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Full Name */
            full_name: string;
            /**
             * Phone Number
             * @description E.164.
             */
            phone_number: string;
            /**
             * Role
             * @enum {string}
             */
            role: "WORKER" | "DISPATCHER" | "MANAGER";
            /** Is Active */
            is_active: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** StaffUpdateRequest */
        StaffUpdateRequest: {
            /** Role */
            role?: ("WORKER" | "DISPATCHER" | "MANAGER") | null;
            /** Is Active */
            is_active?: boolean | null;
        };
        /** StaffUserResponse */
        StaffUserResponse: {
            user: components["schemas"]["StaffMemberView"];
        };
        /** TokenPairResponse */
        TokenPairResponse: {
            /** Access Token */
            access_token: string;
            /**
             * Refresh Token
             * @description The new refresh token; the presented one is revoked.
             */
            refresh_token: string;
        };
        /**
         * UserSummary
         * @description The signed-in user, as returned by login.
         */
        UserSummary: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Full Name */
            full_name: string;
            /**
             * Role
             * @enum {string}
             */
            role: "CITIZEN" | "DISPATCHER" | "WORKER" | "MANAGER";
            /**
             * Kyc Status
             * @enum {string}
             */
            kyc_status: "UNVERIFIED" | "PENDING" | "VERIFIED" | "REJECTED";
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
    request_otp_api_identity_otp_request_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OtpRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OtpRequestResponse"];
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
            /** @description Too Many Requests */
            429: {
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
    signup_api_identity_signup_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SignupRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SignupResponse"];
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
            /** @description Gone */
            410: {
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
            /** @description Too Many Requests */
            429: {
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
    lookup_api_identity_address_lookup_get: {
        parameters: {
            query: {
                lat: number;
                lng: number;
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
                    "application/json": components["schemas"]["AddressLookupResponse"];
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
    put_address_api_identity_me_address_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HomeAddressRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AddressResponse"];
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
    login_api_identity_auth_login_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LoginRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LoginResponse"];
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
    refresh_api_identity_auth_refresh_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RefreshRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TokenPairResponse"];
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
    logout_api_identity_auth_logout_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LogoutRequest"];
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
    password_reset_api_identity_auth_password_reset_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PasswordResetRequest"];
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
            /** @description Gone */
            410: {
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
            /** @description Too Many Requests */
            429: {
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
    jwks_api_identity__well_known_jwks_json_get: {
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
                    "application/json": components["schemas"]["JwksResponse"];
                };
            };
        };
    };
    me_api_identity_me_get: {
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
                    "application/json": components["schemas"]["MeResponse"];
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
        };
    };
    put_device_api_identity_me_devices_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeviceRequest"];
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
    delete_device_api_identity_me_devices__fcm_token__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                fcm_token: string;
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
    list_staff_api_identity_staff_get: {
        parameters: {
            query?: {
                role?: ("WORKER" | "DISPATCHER" | "MANAGER") | null;
                limit?: number;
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
                    "application/json": components["schemas"]["StaffListResponse"];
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
    create_staff_api_identity_staff_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StaffCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StaffUserResponse"];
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
    update_staff_api_identity_staff__user_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StaffUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StaffUserResponse"];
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
    upload_urls_api_identity_kyc_upload_urls_post: {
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
                    "application/json": components["schemas"]["KycUploadUrlsResponse"];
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
    submit_api_identity_kyc_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["KycSubmitRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["KycSubmitResponse"];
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
    kyc_status_api_identity_kyc_status_get: {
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
                    "application/json": components["schemas"]["KycStatusResponse"];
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
        };
    };
}
