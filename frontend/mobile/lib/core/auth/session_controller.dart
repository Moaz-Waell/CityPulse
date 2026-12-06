import 'dart:async';

import 'package:citypulse_mobile/core/auth/jwt_claims.dart';
import 'package:citypulse_mobile/core/auth/session_api.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/auth/session_store.dart';
import 'package:citypulse_mobile/core/network/auth_interceptor.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'session_controller.g.dart';

/// The signed-in session (P1-05 R3, ADR-008 client side, D6-2).
///
/// - Access token: **memory only**. Refresh token + last `user` JSON:
///   [SessionStore] (secure storage).
/// - [restore] runs once at start-up (state is [SessionState.restoring] until
///   it finishes, so the router shows the splash screen).
/// - [refreshAccessToken] is **single-flight**: concurrent callers share one
///   `/auth/refresh` call (two parallel refreshes with the same token would
///   trigger reuse detection and end every session of the user).
/// - Only 401 `TOKEN_REVOKED`/`TOKEN_EXPIRED`/`TOKEN_INVALID` and
///   403 `ACCOUNT_DISABLED` from `/auth/refresh` end the session. Offline,
///   timeouts and 5xx keep it.
@Riverpod(keepAlive: true)
class SessionController extends _$SessionController implements AccessTokenSource {
  String? _accessToken;
  JwtClaims? _claims;
  bool _hasRefreshToken = false;
  Future<String?>? _inflightRefresh;
  Future<void>? _restore;

  /// Bumped whenever a session starts or ends, so a refresh that was in
  /// flight during logout cannot store its (new) refresh token afterwards.
  int _generation = 0;

  static const Set<String> _endingCodes401 = {ProblemCodes.tokenRevoked, ProblemCodes.tokenExpired, ProblemCodes.tokenInvalid};

  @override
  SessionState build() {
    unawaited(Future.microtask(restore));
    return const SessionState.restoring();
  }

  // ---------------------------------------------------------------- actions

  /// Start-up: stored refresh token → `/auth/refresh` → `GET /me`.
  ///
  /// - No stored session → signed out (`/login`).
  /// - Refresh rejected (`TOKEN_*`, `ACCOUNT_DISABLED`) → store cleared, signed out.
  /// - Offline / 5xx → signed in from the cached `user` JSON without an access
  ///   token; the next API call refreshes first ([AuthInterceptor]).
  ///
  /// Idempotent: a second call returns the first call's future.
  Future<void> restore() => _restore ??= _doRestore();

  /// `POST /auth/login`. Throws the server's [Problem] (`INVALID_CREDENTIALS`,
  /// `ACCOUNT_DISABLED`, `VALIDATION_FAILED`, `NETWORK_UNAVAILABLE`, …).
  /// [phoneNumber] is sent as given; the server normalises it to E.164.
  Future<void> login(String phoneNumber, String password) async {
    final response = await ref.read(sessionApiProvider).login(LoginRequest(phoneNumber: phoneNumber, password: password));
    await adoptSession(accessToken: response.accessToken, refreshToken: response.refreshToken, user: response.user);
  }

  /// Starts a session from tokens another endpoint issued (P2-04:
  /// `POST /api/identity/signup` → 201 `{user, access_token, refresh_token}`).
  /// Same storage and state as a successful [login]: refresh token + `user`
  /// JSON to [SessionStore], access token in memory only, state signed in (the
  /// router then redirects by role / KYC status). Throws a [Problem] and stays
  /// signed out if the role is unknown.
  Future<void> adoptSession({required String accessToken, required String refreshToken, required UserSummary user}) async {
    final store = ref.read(sessionStoreProvider);
    _generation++;
    await store.saveRefreshToken(refreshToken);
    _hasRefreshToken = true;
    _setAccessToken(accessToken);
    final claims = _claims;
    final role = UserRole.fromWire(user.role) ?? claims?.role;
    if (role == null) {
      await _endSession(store);
      throw const Problem(code: ProblemCodes.httpError, title: 'Unknown role');
    }
    final sessionUser = SessionUser(
      id: user.id,
      fullName: user.fullName,
      role: role,
      kycStatus: KycStatus.fromWire(user.kycStatus) ?? claims?.kycStatus ?? KycStatus.unverified,
    );
    await store.saveUser(sessionUser);
    _set(SessionState.fromUser(sessionUser));
    AppLog.info('session: signed in (role ${role.wire})');
  }

  /// Single-flight `/auth/refresh` (see [AccessTokenSource.refreshAccessToken]).
  Future<String?> refresh() => refreshAccessToken();

  /// Signs out locally **first** (always succeeds, also offline), then revokes
  /// the refresh token on the server, best effort (`POST /auth/logout` with an
  /// explicit Bearer: `authDio` has no auth interceptor).
  ///
  /// The [addBeforeSignOut] callbacks run first, before anything is cleared,
  /// while the access token is still valid (P2-05: `DELETE /me/devices/{token}`).
  /// A forced sign-out (refresh rejected, 401) does not run them.
  Future<void> logout() async {
    if (state.loggedIn) await _runBeforeSignOut();
    final store = ref.read(sessionStoreProvider);
    final api = ref.read(sessionApiProvider);
    final accessToken = _accessToken;
    String? refreshToken;
    try {
      refreshToken = await store.readRefreshToken();
    } on Object {
      refreshToken = null;
    }
    await _endSession(store);
    AppLog.info('session: signed out');
    if (refreshToken == null || accessToken == null) return;
    try {
      await api.logout(LogoutRequest(refreshToken: refreshToken), accessToken: accessToken);
    } on Object {
      AppLog.warn('session: server logout failed; local session cleared');
    }
  }

  /// P0-05 name, kept for the existing screens.
  Future<void> signOut() => logout();

  /// Time each [addBeforeSignOut] callback may take before sign-out goes ahead.
  static const beforeSignOutTimeout = Duration(seconds: 3);

  final List<Future<void> Function()> _beforeSignOut = [];

  /// Registers [callback] to run (in registration order) at the start of a
  /// user sign-out ([logout]). Best effort: an error or a timeout of
  /// [beforeSignOutTimeout] is logged by type only, and sign-out goes ahead.
  /// Returns a function that removes the callback.
  void Function() addBeforeSignOut(Future<void> Function() callback) {
    _beforeSignOut.add(callback);
    return () => _beforeSignOut.remove(callback);
  }

  Future<void> _runBeforeSignOut() async {
    for (final callback in List.of(_beforeSignOut)) {
      try {
        await callback().timeout(beforeSignOutTimeout);
      } on Object catch (e) {
        AppLog.warn('session: before-sign-out step failed (${e.runtimeType})');
      }
    }
  }

  /// Access token valid for at least [margin] (refreshes first if needed).
  /// Used by the WebSocket client before (re-)authenticating (D6-5).
  Future<String?> freshAccessToken({Duration margin = const Duration(seconds: 60)}) async {
    if (canRefresh && accessTokenExpiresWithin(margin)) await refreshAccessToken();
    return _accessToken;
  }

  // ------------------------------------------------------ AccessTokenSource

  @override
  String? get accessToken => _accessToken;

  @override
  bool get canRefresh => _hasRefreshToken;

  @override
  bool accessTokenExpiresWithin(Duration margin) {
    if (_accessToken == null) return true;
    final claims = _claims;
    return claims != null && claims.expiresWithin(margin);
  }

  @override
  Future<String?> refreshAccessToken() => _inflightRefresh ??= _doRefresh().whenComplete(() => _inflightRefresh = null);

  // -------------------------------------------------------------- internals

  Future<void> _doRestore() async {
    try {
      await _restoreSteps();
    } on Object {
      AppLog.warn('session: restore failed; signed out');
      _set(const SessionState.signedOut());
    }
  }

  Future<void> _restoreSteps() async {
    final store = ref.read(sessionStoreProvider);
    final api = ref.read(sessionApiProvider);
    StoredSession? stored;
    try {
      stored = await store.read();
    } on Object {
      AppLog.warn('session: secure storage unreadable');
    }
    if (stored == null) {
      _set(const SessionState.signedOut());
      return;
    }
    _hasRefreshToken = true;
    final token = await refreshAccessToken();
    if (!_hasRefreshToken) return; // rejected: _endSession already signed out.

    final cached = stored.user;
    if (token == null) {
      // Offline / 5xx: keep the session with the cached user (amendment 1).
      if (cached != null) {
        _set(SessionState.fromUser(cached));
        AppLog.info('session: restored offline (role ${cached.role.wire})');
      } else {
        // No cached role to route with; the refresh token stays stored for the next start.
        _set(const SessionState.signedOut());
      }
      return;
    }

    SessionUser? user;
    try {
      final me = await api.me(accessToken: token);
      user = SessionUser.tryFromJson(me.toJson());
    } on Object {
      user = null; // fall back to the cached user + fresh claims
    }
    user ??= _userFromClaims(cached);
    if (user == null) {
      _set(const SessionState.signedOut());
      return;
    }
    await _saveUserQuietly(store, user);
    _set(SessionState.fromUser(user));
    AppLog.info('session: restored (role ${user.role.wire})');
  }

  Future<String?> _doRefresh() async {
    final store = ref.read(sessionStoreProvider);
    final api = ref.read(sessionApiProvider);
    final generation = _generation;
    String? refreshToken;
    try {
      refreshToken = await store.readRefreshToken();
    } on Object {
      return null; // storage hiccup: keep the session
    }
    if (refreshToken == null) {
      await _endSession(store);
      return null;
    }
    try {
      final pair = await api.refresh(RefreshRequest(refreshToken: refreshToken));
      if (generation != _generation) return null; // signed out meanwhile
      // Store the NEW refresh token first: the old one is revoked now.
      await store.saveRefreshToken(pair.refreshToken);
      _setAccessToken(pair.accessToken);
      await _applyClaims(store);
      return pair.accessToken;
    } on Problem catch (p) {
      if (generation != _generation) return null;
      if (_endsSession(p)) {
        AppLog.info('session: refresh rejected (${p.code}); signing out');
        await _endSession(store);
      } else {
        AppLog.warn('session: refresh failed (${p.code}); session kept');
      }
      return null;
    } on Object {
      AppLog.warn('session: refresh failed (unexpected response); session kept');
      return null;
    }
  }

  static bool _endsSession(Problem p) =>
      (p.status == 401 && _endingCodes401.contains(p.code)) || (p.status == 403 && p.code == ProblemCodes.accountDisabled);

  void _setAccessToken(String token) {
    _accessToken = token;
    _claims = JwtClaims.tryDecode(token);
  }

  /// A refresh may carry a new `kyc_status` (e.g. after e-KYC): update the
  /// guard's state so the router moves the user on.
  Future<void> _applyClaims(SessionStore store) async {
    final claims = _claims;
    if (!ref.mounted) return;
    final current = state;
    if (!current.loggedIn || claims == null || claims.role == null) return;
    final kyc = claims.kycStatus ?? current.kycStatus;
    if (claims.role == current.role && kyc == current.kycStatus) return;
    final next = SessionState(loggedIn: true, role: claims.role, kycStatus: kyc, userId: current.userId, fullName: current.fullName);
    _set(next);
    if (current.userId != null) {
      await _saveUserQuietly(
        store,
        SessionUser(id: current.userId!, fullName: current.fullName ?? '', role: claims.role!, kycStatus: kyc ?? KycStatus.unverified),
      );
    }
  }

  SessionUser? _userFromClaims(SessionUser? cached) {
    final claims = _claims;
    if (claims == null || claims.role == null) return cached;
    return SessionUser(
      id: claims.sub,
      fullName: cached?.id == claims.sub ? cached!.fullName : '',
      role: claims.role!,
      kycStatus: claims.kycStatus ?? KycStatus.unverified,
    );
  }

  Future<void> _endSession(SessionStore store) async {
    _generation++;
    _accessToken = null;
    _claims = null;
    _hasRefreshToken = false;
    try {
      await store.clear();
    } on Object {
      AppLog.warn('session: could not clear secure storage');
    }
    _set(const SessionState.signedOut());
  }

  static Future<void> _saveUserQuietly(SessionStore store, SessionUser user) async {
    try {
      await store.saveUser(user);
    } on Object {
      AppLog.warn('session: could not cache the user');
    }
  }

  void _set(SessionState next) {
    if (ref.mounted) state = next;
  }
}
