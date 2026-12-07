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
  kycRejected('KYC_REJECTED'),

  /// Civic intake (P3-02): params `ticket_ref`, `ticket_id`; link `citypulse://tickets/{ticket_id}`.
  reportAccepted('REPORT_ACCEPTED'),
  reportMerged('REPORT_MERGED'),

  /// Civic intake (P3-02): param `failure_code`; link `citypulse://tickets`.
  reportFailed('REPORT_FAILED');

  new(this.wire);

  final String wire;

  static PushTemplate? fromWire(Object? value) {
    for (final t in values) {
      if (t.wire == value) return t;
    }
    return null;
  }
}

/// A push the app reacts to, from the foreground ([opened] = false) or from
/// a tap on the system notification ([opened] = true).
@immutable
class PushEvent {
  const new({required this.template, required this.opened, this.rejectionCode, this.ticketId, this.failureCode});

  /// Parses FCM `data` (all strings). `null` for templates the app ignores.
  static PushEvent? fromData(Map<String, dynamic> data, {required bool opened}) {
    final template = PushTemplate.fromWire(data['template']);
    if (template == null) return null;
    String? text(String key) {
      final v = data[key];
      return v is String && v.isNotEmpty ? v : null;
    }

    final ticketId = text('ticket_id');
    return PushEvent(
      template: template,
      opened: opened,
      rejectionCode: text('rejection_code'),
      // Only a UUID becomes part of a route.
      ticketId: ticketId != null && _uuid.hasMatch(ticketId) ? ticketId.toLowerCase() : null,
      failureCode: text('failure_code'),
    );
  }

  static final _uuid = RegExp(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$');

  /// The KYC status screen (`KycRoutes.status`): where a tap on a
  /// `citypulse://onboarding/kyc` notification leads (P2-05 R7).
  static const kycStatusRoute = '/onboarding/kyc/status';

  /// My reports (`citypulse://tickets`).
  static const ticketsRoute = '/tickets';

  /// One ticket (`citypulse://tickets/{ticket_id}`).
  static String ticketRoute(String ticketId) => '$ticketsRoute/$ticketId';

  final PushTemplate template;
  final bool opened;
  final String? rejectionCode;

  /// `REPORT_ACCEPTED` / `REPORT_MERGED`: the ticket the report became or joined.
  final String? ticketId;

  /// `REPORT_FAILED`: the receipt's `failure_code`.
  final String? failureCode;

  /// A civic intake result (`REPORT_*`).
  bool get isReport => switch (template) {
    PushTemplate.reportAccepted || PushTemplate.reportMerged || PushTemplate.reportFailed => true,
    PushTemplate.kycVerified || PushTemplate.kycRejected => false,
  };

  /// App route to open when the notification was tapped.
  String get route => switch (template) {
    PushTemplate.kycVerified || PushTemplate.kycRejected => kycStatusRoute,
    PushTemplate.reportAccepted || PushTemplate.reportMerged => ticketId == null ? ticketsRoute : ticketRoute(ticketId!),
    PushTemplate.reportFailed => ticketsRoute,
  };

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

/// Push events the app reacts to (foreground + tapped + the launch notification).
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
