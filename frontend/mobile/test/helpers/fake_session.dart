import 'dart:async';
import 'dart:convert';

import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/auth/session_store.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/trace_interceptor.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;

import 'fake_http.dart';

const testBaseUrl = 'http://gateway.test';

/// Seeded test identities (fake values, same shape as infra/seed).
const testPhone = '+201000000009';
const testPassword = 'CityPulse-dev-2026';

/// Unsigned JWT with the claims the app reads (the app never verifies).
/// Includes `phone` so tests can prove it is never decoded or logged.
String fakeJwt({
  String sub = '7c1a0000-0000-4000-8000-000000000009',
  UserRole role = UserRole.citizen,
  KycStatus kyc = KycStatus.verified,
  Duration ttl = const Duration(minutes: 15),
  int serial = 0,
}) {
  String part(Map<String, Object?> json) => base64Url.encode(utf8.encode(jsonEncode(json))).replaceAll('=', '');
  final exp = DateTime.now().toUtc().add(ttl).millisecondsSinceEpoch ~/ 1000;
  return [
    part({'alg': 'RS256', 'typ': 'JWT', 'kid': 'test'}),
    part({
      'sub': sub,
      'role': role.wire,
      'kyc_status': kyc.wire,
      'phone': testPhone,
      'iss': 'citypulse-identity',
      'aud': 'citypulse',
      'exp': exp,
      'jti': 'jti-$serial',
    }),
    'signature',
  ].join('.');
}

Map<String, Object?> userJson({UserRole role = UserRole.citizen, KycStatus kyc = KycStatus.verified, String name = 'Nour Citizen'}) => {
  'id': '7c1a0000-0000-4000-8000-000000000009',
  'full_name': name,
  'role': role.wire,
  'kyc_status': kyc.wire,
};

/// In-memory [SessionStore] that records what was written.
class MemorySessionStore implements SessionStore {
  new({this.refreshToken, this.user});

  String? refreshToken;
  SessionUser? user;
  final List<String> savedRefreshTokens = [];
  int clears = 0;

  @override
  Future<StoredSession?> read() async => refreshToken == null ? null : StoredSession(refreshToken: refreshToken!, user: user);

  @override
  Future<String?> readRefreshToken() async => refreshToken;

  @override
  Future<void> saveRefreshToken(String refreshToken) async {
    this.refreshToken = refreshToken;
    savedRefreshTokens.add(refreshToken);
  }

  @override
  Future<void> saveUser(SessionUser user) async => this.user = user;

  @override
  Future<void> clear() async {
    clears++;
    refreshToken = null;
    user = null;
  }
}

/// A [ProviderContainer] with a memory store and fake identity / API servers.
class SessionHarness {
  new({required FakeHandler identity, FakeHandler? api, MemorySessionStore? store, List<Override> overrides = const []})
    : store = store ?? MemorySessionStore(),
      identity = FakeAdapter(identity),
      api = FakeAdapter(api ?? (_) => FakeReply.json(200, {'ok': true})) {
    final authDio = Dio(apiBaseOptions(baseUrl: testBaseUrl))
      ..httpClientAdapter = this.identity
      ..interceptors.add(TraceInterceptor(log: logs.add));
    container = ProviderContainer.test(
      overrides: [sessionStoreProvider.overrideWithValue(this.store), authDioProvider.overrideWithValue(authDio), ...overrides],
    );
  }

  final MemorySessionStore store;
  final FakeAdapter identity;
  final FakeAdapter api;
  final List<String> logs = [];
  late final ProviderContainer container;

  SessionController get session => container.read(sessionControllerProvider.notifier);

  SessionState get state => container.read(sessionControllerProvider);

  /// The app's [ApiClient], pointed at the fake API server.
  ApiClient get client {
    final c = container.read(apiClientProvider);
    c.dio
      ..httpClientAdapter = api
      ..options.baseUrl = testBaseUrl;
    return c;
  }

  /// Builds the controller and waits for the start-up restore.
  Future<void> restore() async {
    container.read(sessionControllerProvider);
    await session.restore();
  }
}

/// Stateful fake of the identity Session endpoints (P1-03 contract).
class FakeIdentity {
  new({this.role = UserRole.citizen, this.kyc = KycStatus.verified});

  UserRole role;
  KycStatus kyc;

  /// Overrides the next answers of each endpoint (e.g. offline, TOKEN_REVOKED).
  FakeReply? loginReply;
  FakeReply? refreshReply;
  FakeReply? meReply;
  FakeReply? logoutReply;
  Duration refreshDelay = Duration.zero;

  int refreshCalls = 0;
  int logoutCalls = 0;

  /// Access tokens handed out, newest last.
  final List<String> issued = [];

  String _issue() {
    final t = fakeJwt(role: role, kyc: kyc, serial: issued.length);
    issued.add(t);
    return t;
  }

  FakeReply handle(RequestOptions r) {
    switch (r.path) {
      case '/api/identity/auth/login':
        return loginReply ??
            FakeReply.json(200, {
              'access_token': _issue(),
              'refresh_token': 'rt-login',
              'expires_in': 900,
              'user': userJson(role: role, kyc: kyc),
            });
      case '/api/identity/auth/refresh':
        refreshCalls++;
        return refreshReply ?? FakeReply.json(200, {'access_token': _issue(), 'refresh_token': 'rt-$refreshCalls'}, delay: refreshDelay);
      case '/api/identity/me':
        return meReply ?? FakeReply.json(200, {...userJson(role: role, kyc: kyc), 'address': null});
      case '/api/identity/auth/logout':
        logoutCalls++;
        return logoutReply ?? const FakeReply.noContent();
    }
    return FakeReply.problem(404, 'NOT_FOUND');
  }
}
