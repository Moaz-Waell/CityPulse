import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/notifications/push_bootstrap.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:go_router/go_router.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'push_messages.g.dart';

/// Push templates the app reacts to (P2-03: FCM `data.template`; civic
/// Phase 5 names from architecture.md §20.6). Everything else is ignored.
enum PushTemplate {
  kycVerified('KYC_VERIFIED'),
  kycRejected('KYC_REJECTED'),

  /// Civic intake (P3-02): params `ticket_ref`, `ticket_id`; link `citypulse://tickets/{ticket_id}`.
  reportAccepted('REPORT_ACCEPTED'),
  reportMerged('REPORT_MERGED'),

  /// Civic intake (P3-02): param `failure_code`; link `citypulse://tickets`.
  reportFailed('REPORT_FAILED'),

  /// To the reporter on → RESOLVED ("Confirm or dispute"): `ticket_ref`, `ticket_id`.
  ticketResolved('TICKET_RESOLVED'),

  /// To upvoters (and everyone on CLOSED_AUTO): `ticket_ref`, `ticket_id`, `status`.
  ticketUpdated('TICKET_UPDATED'),

  /// To every subscriber on → REJECTED: `ticket_ref`, `ticket_id`.
  ticketRejected('TICKET_REJECTED'),

  /// To the reporter: `ticket_ref`, `ticket_id`, `decision` (`ACCEPTED`/`REJECTED`).
  disputeDecided('DISPUTE_DECIDED'),

  /// To the new crew: `ticket_ref`, `work_order_id`.
  workOrderAssigned('WORK_ORDER_ASSIGNED'),

  /// To the old crew on reassign: `ticket_ref`.
  workOrderCancelled('WORK_ORDER_CANCELLED');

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
  const new({
    required this.template,
    required this.opened,
    this.rejectionCode,
    this.ticketId,
    this.failureCode,
    this.workOrderId,
    this.ticketRef,
    this.status,
    this.decision,
  });

  /// Parses FCM `data` (all strings). `null` for templates the app ignores.
  static PushEvent? fromData(Map<String, dynamic> data, {required bool opened}) {
    final template = PushTemplate.fromWire(data['template']);
    if (template == null) return null;
    String? text(String key) {
      final v = data[key];
      return v is String && v.isNotEmpty ? v : null;
    }

    // Only a UUID becomes part of a route.
    String? uuid(String key) {
      final v = text(key);
      return v != null && _uuid.hasMatch(v) ? v.toLowerCase() : null;
    }

    return PushEvent(
      template: template,
      opened: opened,
      rejectionCode: text('rejection_code'),
      ticketId: uuid('ticket_id'),
      failureCode: text('failure_code'),
      workOrderId: uuid('work_order_id'),
      ticketRef: text('ticket_ref'),
      status: text('status'),
      decision: text('decision'),
    );
  }

  static final _uuid = RegExp(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$');

  /// The KYC status screen (`KycRoutes.status`): where a tap on a
  /// `citypulse://onboarding/kyc` notification leads (P2-05 R7).
  static const kycStatusRoute = '/onboarding/kyc/status';

  /// My reports (`citypulse://tickets`).
  static const String ticketsRoute = Routes.tickets;

  /// One ticket (`citypulse://tickets/{ticket_id}`).
  static String ticketRoute(String ticketId) => Routes.ticket(ticketId);

  final PushTemplate template;
  final bool opened;
  final String? rejectionCode;

  /// `REPORT_ACCEPTED` / `REPORT_MERGED`: the ticket the report became or joined.
  final String? ticketId;

  /// `REPORT_FAILED`: the receipt's `failure_code`.
  final String? failureCode;

  /// `WORK_ORDER_ASSIGNED`: the new work order (UUID only).
  final String? workOrderId;

  /// `CP-XXXXXXXX` label (Phase 5 templates).
  final String? ticketRef;

  /// `TICKET_UPDATED`: the new ticket status.
  final String? status;

  /// `DISPUTE_DECIDED`: `ACCEPTED` | `REJECTED`.
  final String? decision;

  /// A civic intake result (`REPORT_*`).
  bool get isReport => switch (template) {
    PushTemplate.reportAccepted || PushTemplate.reportMerged || PushTemplate.reportFailed => true,
    _ => false,
  };

  /// A ticket status change for a citizen (`TICKET_*`, `DISPUTE_DECIDED`).
  bool get isTicket => switch (template) {
    PushTemplate.ticketResolved || PushTemplate.ticketUpdated || PushTemplate.ticketRejected || PushTemplate.disputeDecided => true,
    _ => false,
  };

  /// A crew job change (`WORK_ORDER_*`).
  bool get isWorkOrder => template == PushTemplate.workOrderAssigned || template == PushTemplate.workOrderCancelled;

  /// An identity check result (`KYC_*`).
  bool get isKyc => template == PushTemplate.kycVerified || template == PushTemplate.kycRejected;

  /// App route to open when the notification was tapped (§20.6 deep links;
  /// crew paths from the P5-03 route helpers).
  String get route => switch (template) {
    PushTemplate.kycVerified || PushTemplate.kycRejected => kycStatusRoute,
    PushTemplate.reportAccepted ||
    PushTemplate.reportMerged ||
    PushTemplate.ticketResolved ||
    PushTemplate.ticketUpdated ||
    PushTemplate.ticketRejected ||
    PushTemplate.disputeDecided => ticketId == null ? ticketsRoute : ticketRoute(ticketId!),
    PushTemplate.reportFailed => ticketsRoute,
    PushTemplate.workOrderAssigned => workOrderId == null ? Routes.crew : Routes.crewWorkOrder(workOrderId!),
    PushTemplate.workOrderCancelled => Routes.crew,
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

/// Foreground notice (P5-04 R5): a `TICKET_RESOLVED` received while the app
/// is open shows a toast "CP-… is fixed — please check" with "Open". Other
/// foreground pushes only refresh the screens that show them.
void showTicketResolvedNotice(GoRouter router, PushEvent? event) {
  if (event == null || event.opened || event.template != PushTemplate.ticketResolved) return;
  final context = router.routerDelegate.navigatorKey.currentContext;
  if (context == null || !context.mounted) return;
  final l10n = AppLocalizations.of(context);
  final route = event.route;
  CpToast.show(
    context,
    l10n.pushTicketResolved(event.ticketRef ?? ''),
    tone: CpToastTone.success,
    actionLabel: l10n.pushOpen,
    onAction: () => router.go(route),
  );
}
