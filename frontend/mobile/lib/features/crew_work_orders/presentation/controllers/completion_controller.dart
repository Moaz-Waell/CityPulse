import 'dart:async';
import 'dart:typed_data';

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/core/media/image_compressor.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:citypulse_mobile/features/crew_work_orders/data/work_orders_api.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_flows.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_rules.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/crew_providers.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/work_orders_controller.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'completion_controller.g.dart';

enum CompletionPhase {
  /// Finding the work order.
  loading,

  /// Camera open, waiting for the shutter.
  aiming,

  /// Shutter pressed: photo taken, waiting up to 5 s for a fresh fix.
  gettingFix,

  /// No fresh fix in time: "Waiting for GPS…" (nothing sent).
  noFix,

  /// Compressing, uploading, sending (or waiting to resend).
  sending,
  done,

  /// [CompletionState.outcome] says why (geofence, too old, other).
  failed,

  /// `409`: the job changed; the detail screen reloads.
  conflict,
  notAssigned,
}

@immutable
class CompletionState {
  const new({
    this.phase = CompletionPhase.loading,
    this.order,
    this.fix,
    this.photo,
    this.photoFix,
    this.progress,
    this.waiting,
    this.outcome,
  });

  final CompletionPhase phase;
  final WorkOrder? order;

  /// Newest fix from the stream (mocked ones included, R-11).
  final GeoPoint? fix;

  /// Compressed JPEG of the shot being sent.
  final Uint8List? photo;

  /// The fix sent with [photo].
  final GeoPoint? photoFix;

  /// Upload fraction 0–1 while sending.
  final double? progress;

  /// §18 wait before a resend.
  final Duration? waiting;
  final CompletionOutcome? outcome;

  WorkSite? get site => order?.location;

  GeofenceHint get hint => site == null ? const GeofenceHint(GeofenceState.noFix) : geofenceHint(fix, site!);

  bool get shutterEnabled => (phase == CompletionPhase.aiming || phase == CompletionPhase.noFix) && fix != null && !fix!.isMocked;

  bool get canRetake => phase == CompletionPhase.failed || phase == CompletionPhase.noFix;

  bool get canTryAgain => switch (outcome) {
    final CompletionFailed f => phase == CompletionPhase.failed && f.retryable,
    _ => false,
  };

  CompletionState copyWith({
    CompletionPhase? phase,
    WorkOrder? order,
    GeoPoint? fix,
    Uint8List? photo,
    GeoPoint? photoFix,
    double? progress,
    Duration? waiting,
    CompletionOutcome? outcome,
    bool clearShot = false,
    bool clearWaiting = false,
  }) => CompletionState(
    phase: phase ?? this.phase,
    order: order ?? this.order,
    fix: fix ?? this.fix,
    photo: clearShot ? null : (photo ?? this.photo),
    photoFix: clearShot ? null : (photoFix ?? this.photoFix),
    progress: clearShot ? null : (progress ?? this.progress),
    waiting: clearShot || clearWaiting ? null : (waiting ?? this.waiting),
    outcome: clearShot ? null : (outcome ?? this.outcome),
  );
}

/// `/crew/work-orders/:id/complete` (P5-03 R3–R5). The screen owns the
/// camera lease and passes `takePicture`; this controller owns the fix, the
/// shutter time, compression and the [CompletionFlow].
@riverpod
class Completion extends _$Completion {
  StreamSubscription<GeoPoint>? _fixes;
  final List<void Function(GeoPoint)> _fixWaiters = [];
  CompletionFlow? _flow;
  bool _busy = false;

  @override
  CompletionState build(String workOrderId) {
    ref.onDispose(() {
      unawaited(_fixes?.cancel());
      _fixes = null;
      _fixWaiters.clear();
    });
    ref.listen(crewWorkOrdersProvider, (_, _) {});
    unawaited(Future.microtask(_start));
    return const CompletionState();
  }

  DateTime _now() => ref.read(crewClockProvider)();

  Future<void> _start() async {
    final order = await _findOrder();
    if (!ref.mounted) return;
    if (order == null || order.location == null) {
      state = state.copyWith(phase: CompletionPhase.notAssigned);
      return;
    }
    state = state.copyWith(order: order, phase: CompletionPhase.aiming);
    final positions = ref.read(crewPositionsProvider);
    try {
      await positions.ensureAccess();
    } on Object catch (e) {
      AppLog.info('crew: location access failed (${e.runtimeType})');
    }
    if (!ref.mounted) return;
    _fixes = positions.fixes().listen(_onFix, onError: (Object e) => AppLog.info('crew: fix error (${e.runtimeType})'));
  }

  void _onFix(GeoPoint p) {
    if (!ref.mounted) return;
    state = state.copyWith(fix: p);
    for (final w in List.of(_fixWaiters)) {
      w(p);
    }
  }

  Future<WorkOrder?> _findOrder() async {
    final list = ref.read(crewWorkOrdersProvider.notifier);
    await list.settled();
    if (!ref.mounted) return null;
    final known = ref.read(crewWorkOrdersProvider).byId(workOrderId);
    if (known != null) return known;
    await list.refresh();
    return ref.mounted ? ref.read(crewWorkOrdersProvider).byId(workOrderId) : null;
  }

  /// R3: shutter. Records `captured_at` = now, takes the picture, then makes
  /// sure a fresh real fix (≤ 10 s) goes with it — waiting up to 5 s.
  Future<void> shoot(Future<String> Function() takePicture) async {
    if (_busy || !state.shutterEnabled) return;
    final order = state.order;
    if (order == null) return;
    _busy = true;
    try {
      final capturedAt = _now();
      final String path;
      try {
        path = await takePicture();
      } on Object catch (e) {
        AppLog.warn('crew: takePicture failed (${e.runtimeType})');
        return;
      }
      if (!ref.mounted) return;
      var fix = state.fix;
      if (!canComplete(fix, capturedAt)) {
        state = state.copyWith(phase: CompletionPhase.gettingFix);
        fix = await _freshFix();
        if (!ref.mounted) return;
      }
      if (fix == null || !canComplete(fix, _now())) {
        unawaited(ref.read(completionPhotoFilesProvider).delete(path));
        state = state.copyWith(phase: fix != null && fix.isMocked ? CompletionPhase.aiming : CompletionPhase.noFix, clearShot: true);
        return;
      }
      state = state.copyWith(phase: CompletionPhase.sending, photoFix: fix, progress: 0, clearWaiting: true);
      final Uint8List bytes;
      try {
        bytes = await _compress(path);
      } on Object catch (e) {
        AppLog.warn('crew: compression failed (${e.runtimeType})');
        if (ref.mounted) state = state.copyWith(phase: CompletionPhase.failed, outcome: const CompletionFailed());
        return;
      }
      if (!ref.mounted) return;
      state = state.copyWith(photo: bytes);
      _flow = CompletionFlow(
        repo: ref.read(workOrdersRepositoryProvider),
        uploader: ref.read(completionUploaderProvider),
        workOrderId: order.id,
        ticketId: order.ticketId,
        bytes: bytes,
        fix: fix,
        capturedAt: capturedAt,
        sleep: ref.read(crewSleepProvider),
      );
      await _send();
    } finally {
      _busy = false;
    }
  }

  /// "Try again" after a retryable failure: same upload, same body.
  Future<void> tryAgain() async {
    if (_busy || _flow == null || !state.canTryAgain) return;
    _busy = true;
    try {
      state = state.copyWith(phase: CompletionPhase.sending, clearWaiting: true);
      await _send();
    } finally {
      _busy = false;
    }
  }

  /// Back to the camera for a new photo (a new upload, a new key).
  void retake() {
    if (_busy) return;
    _flow = null;
    state = state.copyWith(phase: CompletionPhase.aiming, clearShot: true);
  }

  Future<void> _send() async {
    final outcome = await _flow!.run(
      onProgress: (p) {
        if (!ref.mounted) return;
        state = switch (p) {
          CompletionUploading(:final fraction) => state.copyWith(progress: fraction, clearWaiting: true),
          CompletionSending() => state.copyWith(progress: 1, clearWaiting: true),
          CompletionWaiting(:final delay) => state.copyWith(waiting: delay),
        };
      },
    );
    if (!ref.mounted) return;
    final phase = switch (outcome) {
      CompletionDone() => CompletionPhase.done,
      CompletionConflict() => CompletionPhase.conflict,
      CompletionNotAssigned() => CompletionPhase.notAssigned,
      _ => CompletionPhase.failed,
    };
    state = state.copyWith(phase: phase, outcome: outcome, clearWaiting: true);
    if (phase == CompletionPhase.done) ref.read(crewWorkOrdersProvider.notifier).remove(workOrderId);
  }

  Future<Uint8List> _compress(String path) async {
    final files = ref.read(completionPhotoFilesProvider);
    try {
      final size = await files.size(path);
      return await ref.read(imageCompressorProvider).compressFile(path, width: size.width, height: size.height);
    } finally {
      unawaited(files.delete(path));
    }
  }

  /// The next usable fix from the stream or a one-shot fix, whichever comes
  /// first within [crewFixWait]. A mocked fix ends the wait (blocked, R-11).
  Future<GeoPoint?> _freshFix() async {
    final done = Completer<GeoPoint?>();
    void offer(GeoPoint p) {
      if (done.isCompleted) return;
      if (p.isMocked || canComplete(p, _now())) done.complete(p);
    }

    _fixWaiters.add(offer);
    unawaited(
      ref
          .read(crewPositionsProvider)
          .currentFix()
          .then(offer, onError: (Object e) => AppLog.info('crew: one-shot fix failed (${e.runtimeType})')),
    );
    try {
      return await done.future.timeout(ref.read(crewFixWaitProvider), onTimeout: () => null);
    } finally {
      _fixWaiters.remove(offer);
    }
  }
}
