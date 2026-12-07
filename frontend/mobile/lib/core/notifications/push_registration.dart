import 'dart:async';
import 'dart:io' show Platform;

import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/core/network/trace_interceptor.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:dio/dio.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'push_registration.g.dart';

/// `platform` of `PUT /me/devices` (SAD Table 4.3).
@Riverpod(keepAlive: true)
String pushPlatform(Ref ref) => Platform.isIOS ? 'IOS' : 'ANDROID';

/// Waits between retries of a failed `PUT /me/devices`; the last one repeats
/// while the user stays signed in (injectable for tests).
@Riverpod(keepAlive: true)
List<Duration> pushRetryDelays(Ref ref) => PushRegistration.defaultRetryDelays;

/// Device registration for push (P2-05 R7, P2-01 devices API).
///
/// - Once per sign-in (user id `null` → id, or a different id): FCM token →
///   `PUT /api/identity/me/devices {fcm_token, platform}`.
/// - FCM `onTokenRefresh` while signed in → `PUT` again.
/// - A failed `PUT` (e.g. the session was restored offline) is retried after
///   [retryDelays] while the user stays signed in.
/// - User sign-out → `DELETE /api/identity/me/devices/{fcm_token}` **before**
///   the session is cleared ([SessionController.addBeforeSignOut]), also when
///   no `PUT` succeeded in this app run (the server may still hold the token
///   from an earlier one). A forced sign-out skips it: the server drops dead
///   tokens itself (P2-03).
/// - Firebase missing ([PushGateway] `null`) → no calls at all.
///
/// Best effort: failures are logged by type only. The token is never logged.
class PushRegistration {
  new({
    required this.gateway,
    required this.client,
    required this.platform,
    required this.deleteDevice,
    this.retryDelays = defaultRetryDelays,
  });

  static const devicesPath = '/api/identity/me/devices';

  static const defaultRetryDelays = [Duration(seconds: 5), Duration(seconds: 15), Duration(seconds: 30), Duration(seconds: 60)];

  final PushGateway gateway;
  final ApiClient client;
  final String platform;

  /// `DELETE /me/devices/{fcm_token}`. Not through [client]: the shared trace
  /// log prints request paths, and this path holds the token.
  final Future<void> Function(String fcmToken) deleteDevice;

  /// Waits before each retry of a failed `PUT`; the last one repeats.
  final List<Duration> retryDelays;

  String? _registeredToken;
  bool _signedIn = false;
  StreamSubscription<String>? _refreshSub;

  // A token whose PUT failed, waiting for [_retry].
  String? _pendingToken;
  Timer? _retry;
  int _failures = 0;

  /// Called when a user signs in (or the account changes).
  Future<void> onSignedIn() async {
    _signedIn = true;
    _failures = 0;
    _refreshSub ??= gateway.onTokenRefresh.listen((token) => unawaited(_put(token)));
    try {
      final token = await gateway.getToken();
      if (token != null && token.isNotEmpty && _signedIn) await _put(token);
    } on Object catch (e) {
      AppLog.warn('push: no FCM token (${e.runtimeType})');
    }
  }

  /// Before-sign-out step: removes this device from the account.
  Future<void> unregister() async {
    _signedIn = false;
    _cancelRetry();
    var token = _registeredToken ?? _pendingToken;
    _registeredToken = null;
    _pendingToken = null;
    if (token == null) {
      // No PUT succeeded in this app run, but an earlier run may have
      // registered this device: remove the current token anyway.
      try {
        token = await gateway.getToken();
      } on Object catch (e) {
        AppLog.warn('push: no FCM token (${e.runtimeType})');
      }
    }
    if (token == null || token.isEmpty) return;
    try {
      await deleteDevice(token);
      AppLog.info('push: device unregistered');
    } on Object catch (e) {
      AppLog.warn('push: unregister failed (${e.runtimeType})');
    }
  }

  /// The session ended without [unregister] (forced sign-out): forget locally.
  void onSignedOut() {
    _signedIn = false;
    _cancelRetry();
    _registeredToken = null;
    _pendingToken = null;
  }

  Future<void> _put(String token) async {
    if (!_signedIn) return;
    _retry?.cancel();
    _pendingToken = token;
    try {
      await client.put(devicesPath, body: {'fcm_token': token, 'platform': platform});
      _registeredToken = token;
      if (_pendingToken == token) _pendingToken = null;
      _failures = 0;
      AppLog.info('push: device registered');
    } on Object catch (e) {
      AppLog.warn('push: register failed (${e.runtimeType})');
      _scheduleRetry();
    }
  }

  void _scheduleRetry() {
    if (!_signedIn || retryDelays.isEmpty) return;
    final delay = retryDelays[_failures < retryDelays.length ? _failures : retryDelays.length - 1];
    _failures++;
    _retry = Timer(delay, () {
      final token = _pendingToken;
      if (token != null && _signedIn) unawaited(_put(token));
    });
  }

  void _cancelRetry() {
    _retry?.cancel();
    _retry = null;
    _failures = 0;
  }

  Future<void> dispose() async {
    _cancelRetry();
    await _refreshSub?.cancel();
  }
}

/// Keeps device registration in step with the session. `null` without Firebase.
@Riverpod(keepAlive: true)
PushRegistration? pushRegistration(Ref ref) {
  final gateway = ref.watch(pushGatewayProvider);
  if (gateway == null) return null;
  final registration = PushRegistration(
    gateway: gateway,
    client: ref.read(apiClientProvider),
    platform: ref.read(pushPlatformProvider),
    deleteDevice: (token) => _deleteDevice(ref, token),
    retryDelays: ref.read(pushRetryDelaysProvider),
  );
  final removeHook = ref.read(sessionControllerProvider.notifier).addBeforeSignOut(registration.unregister);

  void apply(SessionState? previous, SessionState next) {
    final before = previous?.loggedIn ?? false ? previous?.userId : null;
    final now = next.loggedIn ? next.userId : null;
    if (now != null && now != before) {
      unawaited(registration.onSignedIn());
    } else if (now == null && before != null) {
      registration.onSignedOut();
    }
  }

  ref
    ..listen<SessionState>(sessionControllerProvider, apply, fireImmediately: true)
    ..onDispose(() {
      removeHook();
      unawaited(registration.dispose());
    });
  return registration;
}

/// Tapped KYC notifications (open [PushEvent.route]). Events, not route
/// strings: two taps in a row must both navigate (equal values would be
/// merged). Watching it (from `app.dart`) also starts [pushRegistrationProvider].
@Riverpod(keepAlive: true)
Stream<PushEvent> pushOpenedEvents(Ref ref) {
  ref.watch(pushRegistrationProvider);
  final controller = StreamController<PushEvent>();
  ref
    ..listen(pushEventsProvider, (_, next) {
      final event = next.value;
      if (event != null && event.opened && !controller.isClosed) controller.add(event);
    }, fireImmediately: true)
    ..onDispose(controller.close);
  return controller.stream;
}

/// Plain Dio for the device DELETE (no interceptors, own redacted log line).
@Riverpod(keepAlive: true)
Dio pushDevicesDio(Ref ref) {
  final dio = Dio(apiBaseOptions());
  ref.onDispose(dio.close);
  return dio;
}

/// Runs inside the before-sign-out step, so the access token is still valid.
Future<void> _deleteDevice(Ref ref, String token) async {
  final access = await ref.read(sessionControllerProvider.notifier).freshAccessToken();
  if (access == null) return;
  const path = PushRegistration.devicesPath;
  try {
    final response = await ref
        .read(pushDevicesDioProvider)
        .delete<void>(
          '$path/${Uri.encodeComponent(token)}',
          options: Options(headers: {'Authorization': 'Bearer $access', requestIdHeader: uuidV4()}),
        );
    AppLog.info('HTTP DELETE $path/<fcm_token> → ${response.statusCode}');
  } on DioException catch (e) {
    AppLog.info('HTTP DELETE $path/<fcm_token> → ${e.response?.statusCode ?? e.type.name}');
    throw ProblemMapper.fromDioException(e);
  }
}
