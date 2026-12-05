/* GENERATED FILE — do not edit. Source: docs/api/openapi-identity.json. Run `npm run gen:api`. */
export interface paths {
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
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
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
            /**
             * Address
             * @description Home address; null until the citizen sets it (P2-01).
             */
            address?: {
                [key: string]: unknown;
            } | null;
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
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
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
}
