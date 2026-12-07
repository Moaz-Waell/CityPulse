import 'dart:async';

import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/data/kyc_api_repository.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_status_watcher.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/status_poll_policy.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'kyc_status_controller.g.dart';

/// Poll cadence + clock (overridden in tests with a fake clock).
@riverpod
KycPollTiming kycPollTiming(Ref ref) => const KycPollTiming();

@immutable
class KycPollTiming {
  const new({this.policy = const StatusPollPolicy(), this.delay = _delay, this.now = _now});

  final StatusPollPolicy policy;
  final Future<void> Function(Duration) delay;
  final DateTime Function() now;

  static Future<void> _delay(Duration d) => Future<void>.delayed(d);
  static DateTime _now() => DateTime.now().toUtc();
}

@immutable
class KycStatusViewState {
  const new({this.result, this.error, this.finishing = false, this.done = false, this.refreshFailed = false});

  /// Last `GET /kyc/status` answer (`null` until the first one).
  final KycStatusResult? result;

  /// Last poll failure (polling goes on).
  final Problem? error;

  /// VERIFIED: refreshing the session.
  final bool finishing;

  /// VERIFIED and the session says so: go home.
  final bool done;

  /// VERIFIED but the refresh failed or still shows the old status.
  final bool refreshFailed;

  KycStatusViewState copyWith({
    KycStatusResult? result,
    Problem? error,
    bool clearError = false,
    bool? finishing,
    bool? done,
    bool? refreshFailed,
  }) => KycStatusViewState(
    result: result ?? this.result,
    error: clearError ? null : (error ?? this.error),
    finishing: finishing ?? this.finishing,
    done: done ?? this.done,
    refreshFailed: refreshFailed ?? this.refreshFailed,
  );
}

/// Status screen (P2-05 R6): polls `GET /kyc/status` (3 s for 30 s, then
/// 10 s) while the screen is open, polls at once on a KYC push, and on
/// `VERIFIED` refreshes the session once (D7-2) and checks the new claim.
@riverpod
class KycStatusController extends _$KycStatusController {
  KycStatusWatcher? _watcher;
  bool _refreshStarted = false;

  @override
  KycStatusViewState build() {
    final timing = ref.read(kycPollTimingProvider);
    final repository = ref.read(kycRepositoryProvider);
    final watcher = _watcher = KycStatusWatcher(
      fetch: repository.status,
      onResult: _onResult,
      onError: (e) {
        if (ref.mounted && e is Problem) state = state.copyWith(error: e);
      },
      policy: timing.policy,
      delay: timing.delay,
      now: timing.now,
    );
    ref
      ..listen(pushEventsProvider, (_, next) {
        if (next.value != null && !next.value!.isReport) watcher.poke();
      })
      ..onDispose(watcher.stop);
    unawaited(Future.microtask(watcher.start));
    return const KycStatusViewState();
  }

  /// A push arrived (also called by the screen): poll now.
  void poke() => _watcher?.poke();

  void _onResult(KycStatusResult result) {
    if (!ref.mounted) return;
    state = state.copyWith(result: result, clearError: true);
    if (result.status == KycStatus.verified && !_refreshStarted) {
      _refreshStarted = true;
      unawaited(_finishVerified());
    }
  }

  Future<void> _finishVerified() async {
    state = state.copyWith(finishing: true, refreshFailed: false);
    final session = ref.read(sessionControllerProvider.notifier);
    await session.refresh();
    if (!ref.mounted) return;
    final ok = ref.read(sessionControllerProvider).kycStatus == KycStatus.verified;
    state = state.copyWith(finishing: false, done: ok, refreshFailed: !ok);
  }

  /// "Try again" after [KycStatusViewState.refreshFailed].
  Future<void> retryRefresh() async {
    if (state.finishing) return;
    await _finishVerified();
  }
}
