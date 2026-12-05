import 'dart:convert';

import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'session_store.g.dart';

/// What survives an app restart: the refresh token and the last `user` JSON.
/// The access token is **never** persisted (memory only, P1-05 R3).
@immutable
class StoredSession {
  const new({required this.refreshToken, this.user});

  final String refreshToken;

  /// Cached for an offline restore; `null` if it was never stored or unreadable.
  final SessionUser? user;

  @override
  String toString() => 'StoredSession(user: $user)';
}

/// Persistence port for the session (fake in tests).
abstract interface class SessionStore {
  Future<StoredSession?> read();

  Future<String?> readRefreshToken();

  /// Called **immediately** when `/auth/refresh` or `/auth/login` returns:
  /// the old refresh token is already revoked on the server.
  Future<void> saveRefreshToken(String refreshToken);

  Future<void> saveUser(SessionUser user);

  Future<void> clear();
}

/// [SessionStore] on `flutter_secure_storage` (Android Keystore-backed
/// AES-GCM by default in v11, iOS Keychain).
class SecureSessionStore implements SessionStore {
  new([FlutterSecureStorage? storage]) : _storage = storage ?? const FlutterSecureStorage();

  final FlutterSecureStorage _storage;

  static const _refreshKey = 'cp.session.refresh_token';
  static const _userKey = 'cp.session.user';

  @override
  Future<StoredSession?> read() async {
    final refresh = await _storage.read(key: _refreshKey);
    if (refresh == null || refresh.isEmpty) return null;
    final rawUser = await _storage.read(key: _userKey);
    SessionUser? user;
    if (rawUser != null) {
      try {
        final json = jsonDecode(rawUser);
        if (json is Map<String, dynamic>) user = SessionUser.tryFromJson(json);
      } on FormatException {
        user = null;
      }
    }
    return StoredSession(refreshToken: refresh, user: user);
  }

  @override
  Future<String?> readRefreshToken() => _storage.read(key: _refreshKey);

  @override
  Future<void> saveRefreshToken(String refreshToken) => _storage.write(key: _refreshKey, value: refreshToken);

  @override
  Future<void> saveUser(SessionUser user) => _storage.write(key: _userKey, value: jsonEncode(user.toJson()));

  @override
  Future<void> clear() async {
    await _storage.delete(key: _refreshKey);
    await _storage.delete(key: _userKey);
  }
}

@Riverpod(keepAlive: true)
SessionStore sessionStore(Ref ref) => SecureSessionStore();
