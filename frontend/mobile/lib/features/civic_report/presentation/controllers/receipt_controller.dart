import 'dart:async';

import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/features/civic_report/data/civic_intake_api.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/domain/receipt_poller.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'receipt_controller.g.dart';

/// Poll cadence (tests may pass a shorter one).
@Riverpod(keepAlive: true)
ReceiptPollPolicy receiptPollPolicy(Ref ref) => const ReceiptPollPolicy();

/// What the receipt screen shows.
@immutable
class ReceiptViewState {
  const new({this.receipt, this.gone = false, this.timedOut = false, this.error});

  /// The latest answer; `null` before the first one.
  final IntakeReceipt? receipt;

  /// `404 RECEIPT_NOT_FOUND`: "Check My reports".
  final bool gone;

  /// Still `QUEUED` after 2 min: polling stopped.
  final bool timedOut;

  /// The last poll failed (polling continues).
  final Problem? error;

  ReceiptStatus get status => receipt?.status ?? ReceiptStatus.queued;

  bool get finished => gone || timedOut || status.isFinal;
}

/// Polls `GET /receipts/{id}` while the receipt screen is open (P3-03 R6):
/// every 2 s for 20 s, then every 5 s up to 2 min; stops on a final state, a
/// `404`, or when the screen is left (auto-dispose cancels the poller). A
/// `REPORT_*` push polls at once.
@riverpod
class ReceiptController extends _$ReceiptController {
  ReceiptPoller? _poller;

  @override
  ReceiptViewState build(String receiptId) {
    final repository = ref.watch(civicIntakeRepositoryProvider);
    final poller = ReceiptPoller(
      fetch: () => repository.receipt(receiptId),
      policy: ref.watch(receiptPollPolicyProvider),
      onEvent: _onEvent,
    );
    _poller = poller;
    ref
      ..onDispose(poller.cancel)
      ..listen(pushEventsProvider, (_, next) {
        final event = next.value;
        if (event != null && event.isReport) poller.pollNow();
      });
    unawaited(Future.microtask(poller.start));
    return const ReceiptViewState();
  }

  void _onEvent(ReceiptPollEvent event) {
    if (!ref.mounted) return;
    state = switch (event) {
      ReceiptPolled(:final receipt) => ReceiptViewState(receipt: receipt),
      ReceiptGone() => ReceiptViewState(receipt: state.receipt, gone: true),
      ReceiptPollTimedOut() => ReceiptViewState(receipt: state.receipt, timedOut: true),
      ReceiptPollError(:final problem) => ReceiptViewState(receipt: state.receipt, error: problem),
    };
  }

  /// Polls now (e.g. pull to refresh).
  void refresh() => _poller?.pollNow();
}
