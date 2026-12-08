import 'dart:async';
import 'dart:ui';

import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/location/foreground_tracking.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/trace_interceptor.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:citypulse_mobile/features/sos/data/sos_api.dart';
import 'package:citypulse_mobile/features/sos/data/sos_location.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_catalog.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_send_flow.dart';
import 'package:citypulse_mobile/features/sos/presentation/controllers/sos_alert_controller.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';
import 'package:url_launcher/url_launcher.dart';

part 'sos_send_controller.g.dart';

/// Builds the SOS send flow (tests override it with fake clocks / timers).
@Riverpod(keepAlive: true)
SosSendFlow sosSendFlow(Ref ref) =>
    SosSendFlow(repository: ref.watch(sosRepositoryProvider), fixes: ref.watch(sosFixSourceProvider), newKey: uuidV4, log: AppLog.info);

/// Opens the dialer with `tel:<number>` (no `CALL_PHONE`; the user presses call).
typedef Dialer = Future<bool> Function(String number);

@Riverpod(keepAlive: true)
Dialer dialer(Ref ref) => (number) async {
  try {
    return await launchUrl(Uri(scheme: 'tel', path: number));
  } on Object {
    AppLog.warn('direct dial: no dialer');
    return false;
  }
};

/// Texts of the tracking notification (the controller has no `BuildContext`).
@Riverpod(keepAlive: true)
AppLocalizations sosNotificationL10n(Ref ref) {
  final locale = PlatformDispatcher.instance.locale;
  final supported = AppLocalizations.supportedLocales.any((l) => l.languageCode == locale.languageCode);
  return lookupAppLocalizations(supported ? Locale(locale.languageCode) : const Locale('en'));
}

enum SosSendPhase { idle, locating, waitingForFix, sending, delivered, rejected }

@immutable
class SosSendState {
  const new({this.phase = SosSendPhase.idle, this.showDirectDial = false, this.retryWaitSeconds, this.problem, this.receipt});

  final SosSendPhase phase;

  /// `CpDirectDialPanel` is on screen (no fix, 3 s without answer, 503/504,
  /// network error or a refusal). Stays until the SOS is received.
  final bool showDirectDial;

  /// The last wait before a resend ("Trying again in N s").
  final int? retryWaitSeconds;
  final Problem? problem;
  final SosReceipt? receipt;

  bool get busy => phase == SosSendPhase.locating || phase == SosSendPhase.waitingForFix || phase == SosSendPhase.sending;

  SosSendState copyWith({SosSendPhase? phase, bool? showDirectDial, int? retryWaitSeconds, Problem? problem, SosReceipt? receipt}) =>
      SosSendState(
        phase: phase ?? this.phase,
        showDirectDial: showDirectDial ?? this.showDirectDial,
        retryWaitSeconds: retryWaitSeconds ?? this.retryWaitSeconds,
        problem: problem ?? this.problem,
        receipt: receipt ?? this.receipt,
      );

  @override
  String toString() => 'SosSendState(${phase.name}, dial: $showDirectDial)';
}

/// One SOS attempt at a time (P4-05 R2/R3). Kept alive, so a retry loop
/// continues while the user is in the dialer or on another screen.
///
/// Permissions never delay the send: the foreground service starts only if
/// location is already granted (it never asks), and the notification
/// permission is asked after the first `POST` has gone out, not awaited.
@Riverpod(keepAlive: true)
class SosSendController extends _$SosSendController {
  bool _disposed = false;

  @override
  SosSendState build() {
    ref.onDispose(() => _disposed = true);
    return const SosSendState();
  }

  /// A finished attempt is forgotten when the SOS screen opens again.
  void resetIfDone() {
    if (!state.busy) state = const SosSendState();
  }

  /// Panic (UNCLASSIFIED, no sub-type) or a branch + sub-option.
  Future<SosReceipt?> send(SosBranch branch, [SosSubType? subType]) async {
    if (state.busy) return null;
    state = const SosSendState(phase: SosSendPhase.locating);
    final l10n = ref.read(sosNotificationL10nProvider);
    final service = ref.read(foregroundTrackingProvider);
    // D2: start now, while the app is visible (Android 12+ refuses later from the dialer).
    unawaited(service.start(title: l10n.sosNotificationTitle, text: l10n.sosNotificationSending));
    var notificationAsked = false;

    final receipt = await ref
        .read(sosSendFlowProvider)
        .run(
          branch,
          subType,
          cancelled: () => _disposed,
          onEvent: (event) {
            if (_disposed) return;
            switch (event) {
              case SosLocating():
                state = state.copyWith(phase: SosSendPhase.locating);
              case SosWaitingForFix():
                state = state.copyWith(phase: SosSendPhase.waitingForFix, showDirectDial: true);
              case SosSending():
                state = state.copyWith(phase: SosSendPhase.sending);
                if (!notificationAsked) {
                  notificationAsked = true;
                  unawaited(service.requestNotificationPermission());
                }
              case SosSlow():
                state = state.copyWith(showDirectDial: true);
              case SosRetrying(:final delay, :final problem):
                state = state.copyWith(retryWaitSeconds: delay.inSeconds, problem: problem);
              case SosDelivered(:final receipt, :final elapsed):
                AppLog.info('sos: ${receipt.status.wire} answer in ${elapsed.inMilliseconds} ms');
                state = SosSendState(phase: SosSendPhase.delivered, receipt: receipt);
                // R4: tracking starts with the 201/200, not with the status screen's first
                // frame (the app may be in the dialer, or the SOS screen may be gone).
                ref.read(sosAlertControllerProvider(receipt.emergencyId));
              case SosRejected(:final problem):
                AppLog.warn('sos: refused (${problem.status} ${problem.code})');
                state = state.copyWith(phase: SosSendPhase.rejected, showDirectDial: true, problem: problem);
            }
          },
        );
    if (receipt == null && !_disposed) unawaited(service.stop());
    return receipt;
  }
}
