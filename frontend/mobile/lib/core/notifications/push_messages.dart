import 'dart:async';

import 'package:citypulse_mobile/core/notifications/push_bootstrap.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'push_messages.g.dart';

/// Push templates the app reacts to (P2-03: FCM `data.template`). Everything
/// else is ignored until P5-04.
enum PushTemplate {
  kycVerified('KYC_VERIFIED'),
  kycRejected('KYC_REJECTED');

  new(this.wire);

  final String wire;

  static PushTemplate? fromWire(Object? value) {
    for (final t in values) {
      if (t.wire == value) return t;
    }
    return null;
  }
}

/// A KYC push, from the foreground ([opened] = false) or from a tap on the
/// system notification ([opened] = true).
@immutable
class PushEvent {
  const new({required this.template, required this.opened, this.rejectionCode});

  /// Parses FCM `data` (all strings). `null` for templates the app ignores.
  static PushEvent? fromData(Map<String, dynamic> data, {required bool opened}) {
    final template = PushTemplate.fromWire(data['template']);
    if (template == null) return null;
    final code = data['rejection_code'];
    return PushEvent(template: template, opened: opened, rejectionCode: code is String && code.isNotEmpty ? code : null);
  }

  /// The KYC status screen (`KycRoutes.status`): where a tap on a
  /// `citypulse://onboarding/kyc` notification leads (P2-05 R7).
  static const kycStatusRoute = '/onboarding/kyc/status';

  final PushTemplate template;
  final bool opened;
  final String? rejectionCode;

  /// App route to open when the notification was tapped.
  String get route => kycStatusRoute;

  @override
  String toString() => 'PushEvent(${template.wire}, opened: $opened)';
}

/// The FCM calls the app makes, behind an interface so tests (and builds
/// without Firebase) never touch the plugin.
abstract interface class PushGateway {
  Future<String?> getToken();
  Stream<String> get onTokenRefresh;

  /// `data` of messages received while the app is in the foreground.
  Stream<Map<String, dynamic>> get foregroundData;

  /// `data` of notifications the user tapped while the app was in the background.
  Stream<Map<String, dynamic>> get openedData;

  /// `data` of the notification that launched the app, if any.
  Future<Map<String, dynamic>?> initialData();

  /// Android 13+ `POST_NOTIFICATIONS` prompt (no-op below 13).
  Future<void> requestPermission();
}

class FirebasePushGateway implements PushGateway {
  FirebaseMessaging get _fm => FirebaseMessaging.instance;

  // firebase_messaging 17 deprecates the registration token in favour of the
  // Installation ID (`register()` + `onRegistered`), a different send target.
  // The P2-03 worker sends to registration tokens (FCM v1 `message.token`),
  // so the token API stays until the worker moves (reported in P2-05 §9).
  @override
  // Registration token on purpose (see above).
  // ignore: deprecated_member_use
  Future<String?> getToken() => _fm.getToken();

  @override
  // Registration token on purpose (see above).
  // ignore: deprecated_member_use
  Stream<String> get onTokenRefresh => _fm.onTokenRefresh;

  @override
  Stream<Map<String, dynamic>> get foregroundData => FirebaseMessaging.onMessage.map((m) => m.data);

  @override
  Stream<Map<String, dynamic>> get openedData => FirebaseMessaging.onMessageOpenedApp.map((m) => m.data);

  @override
  Future<Map<String, dynamic>?> initialData() async => (await _fm.getInitialMessage())?.data;

  @override
  Future<void> requestPermission() async {
    await _fm.requestPermission();
  }
}

/// `null` when Firebase is not configured (push off).
@Riverpod(keepAlive: true)
PushGateway? pushGateway(Ref ref) => ref.watch(pushAvailableProvider) ? FirebasePushGateway() : null;

/// KYC push events (foreground + tapped + the launch notification).
@Riverpod(keepAlive: true)
Stream<PushEvent> pushEvents(Ref ref) {
  final gateway = ref.watch(pushGatewayProvider);
  if (gateway == null) return const Stream.empty();
  final controller = StreamController<PushEvent>.broadcast();
  void add(Map<String, dynamic> data, {required bool opened}) {
    final event = PushEvent.fromData(data, opened: opened);
    if (event != null && !controller.isClosed) controller.add(event);
  }

  final subs = [gateway.foregroundData.listen((d) => add(d, opened: false)), gateway.openedData.listen((d) => add(d, opened: true))];
  unawaited(
    gateway.initialData().then((d) {
      if (d != null) add(d, opened: true);
    }, onError: (Object _) {}),
  );
  ref.onDispose(() {
    for (final s in subs) {
      unawaited(s.cancel());
    }
    unawaited(controller.close());
  });
  return controller.stream;
}
