import 'dart:async';

import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:flutter/scheduler.dart';
import 'package:material_ui/material_ui.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'kyc_camera_controller.g.dart';

enum KycCameraStatus { closed, opening, ready, failed }

/// The KYC flow's one camera.
@immutable
class KycCameraState {
  const new({this.status = KycCameraStatus.closed, this.facing, this.camera, this.error, this.generation = 0});

  final KycCameraStatus status;
  final CameraFacing? facing;

  /// Set while [KycCameraStatus.opening] or [KycCameraStatus.ready].
  final CaptureCamera? camera;

  /// Set when [KycCameraStatus.failed].
  final CameraUnavailable? error;

  /// Changes whenever a camera is opened or closed (a screen restarts its frames on a new one).
  final int generation;

  /// The camera when it is open on [facing], else `null`.
  CaptureCamera? readyFor(CameraFacing facing) => status == KycCameraStatus.ready && this.facing == facing ? camera : null;

  @override
  String toString() => 'KycCameraState($status, $facing, gen $generation)';
}

/// A screen's claim on the camera. The newest lease is the active one: only
/// it may start frames or take a picture.
final class KycCameraLease {
  new(this.facing);

  final CameraFacing facing;
}

/// Owns the camera for the whole KYC flow (P2-05 R2, R5; live-check bug #6):
///
/// - ID front and ID back share **one** back-lens controller: the back screen
///   takes over the open camera and swaps the frame handler.
/// - Opening and closing run one at a time; switching lens (back → selfie)
///   **awaits** the old controller's `dispose()` before the new one opens.
/// - When no screen holds a lease after a frame, the camera is closed.
/// - App lifecycle as the `camera` docs say: release on `inactive`, reopen on
///   `resumed` (only an open camera is released, so the permission dialog,
///   which also makes the app inactive, does not loop).
/// - No preview frames for [noFramesLimit] → [KycCameraStatus.failed] (the
///   screen shows "Try again"), never a silent black preview.
@Riverpod(keepAlive: true)
class KycCamera extends _$KycCamera with WidgetsBindingObserver {
  static const noFramesLimit = Duration(seconds: 3);

  final List<KycCameraLease> _leases = [];
  Future<void> _tail = Future.value();
  Timer? _watchdog;
  bool _closeScheduled = false;

  // A failed camera's release, awaited before the next camera opens.
  Future<void> _releasing = Future.value();

  // The camera this notifier created and has not released yet (read on
  // dispose, where `state` may not be touched).
  CaptureCamera? _owned;

  // Lifecycle: the camera was released on `inactive` and should come back.
  bool _reopenOnResume = false;
  // The app was hidden (Settings, home) while a lease was held.
  bool _hidden = false;

  @override
  KycCameraState build() {
    WidgetsBinding.instance.addObserver(this);
    ref.onDispose(() {
      WidgetsBinding.instance.removeObserver(this);
      _disarm();
      final cam = _owned;
      _owned = null;
      if (cam != null) unawaited(cam.dispose());
    });
    return const KycCameraState();
  }

  /// Claims the camera on [facing] and opens it (or keeps the open one).
  /// Call [release] with the returned lease when the screen goes away.
  KycCameraLease acquire(CameraFacing facing) {
    final lease = KycCameraLease(facing);
    _leases.add(lease);
    unawaited(_enqueue(() => _open(lease)));
    return lease;
  }

  /// Drops [lease]. The camera closes after the current frame if nobody
  /// claimed it again (a screen replacing another keeps it open).
  void release(KycCameraLease lease) {
    final wasActive = _isActive(lease);
    _leases.remove(lease);
    if (wasActive) _disarm();
    if (_leases.isEmpty) _scheduleCloseWhenIdle();
  }

  /// Closes and reopens the camera for the active lease ("Try again").
  Future<void> retry() => _enqueue(() async {
    await _close();
    if (_leases.isNotEmpty) await _open(_leases.last);
  });

  /// Starts (or takes over) the frame stream for the active [lease].
  Future<void> startFrames(
    KycCameraLease lease,
    FutureOr<void> Function(CameraFrame frame) onFrame, {
    Duration minInterval = const Duration(milliseconds: 120),
  }) async {
    final cam = _cameraFor(lease);
    if (cam == null) return;
    _arm();
    try {
      await cam.startFrames(onFrame, minInterval: minInterval, onRawFrame: _kick);
    } on CameraUnavailable catch (e) {
      _fail(cam, e);
    }
  }

  Future<void> stopFrames(KycCameraLease lease) async {
    if (!_isActive(lease)) return;
    _disarm();
    await state.camera?.stopFrames();
  }

  /// Throws [CameraUnavailable] if [lease] is not active or the camera is not open.
  Future<String> takePicture(KycCameraLease lease) async {
    final cam = _cameraFor(lease);
    if (cam == null) throw const CameraUnavailable();
    _disarm();
    return await cam.takePicture();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    switch (state) {
      case AppLifecycleState.inactive:
        // Only an open camera is released (the permission dialog also sends `inactive`).
        if (this.state.status != KycCameraStatus.ready) return;
        _reopenOnResume = true;
        _disarm();
        unawaited(_enqueue(_close));
      case AppLifecycleState.hidden || AppLifecycleState.paused:
        if (_leases.isNotEmpty) _hidden = true;
      case AppLifecycleState.resumed:
        // Back from Settings after a refusal: try again on its own.
        final retryFailed = _hidden && this.state.status == KycCameraStatus.failed;
        final reopen = _reopenOnResume || retryFailed;
        _reopenOnResume = false;
        _hidden = false;
        if (reopen && _leases.isNotEmpty) unawaited(retry());
      case AppLifecycleState.detached:
        return;
    }
  }

  bool _isActive(KycCameraLease lease) => _leases.isNotEmpty && identical(_leases.last, lease);

  CaptureCamera? _cameraFor(KycCameraLease lease) => _isActive(lease) ? state.readyFor(lease.facing) : null;

  /// Runs open/close operations one after another.
  Future<void> _enqueue(Future<void> Function() op) {
    final result = _tail.then((_) => op());
    _tail = result.then((_) {}, onError: (Object _) {});
    return result;
  }

  Future<void> _open(KycCameraLease lease) async {
    // A newer screen took over (its own open is queued) or nobody wants it.
    if (!_isActive(lease)) return;
    final current = state;
    if (current.readyFor(lease.facing) != null) return; // shared: ID front → ID back
    await _close(); // other lens: wait until it is fully released
    if (!_isActive(lease)) return;
    final cam = ref.read(captureCameraFactoryProvider)(lease.facing);
    _owned = cam;
    state = KycCameraState(status: KycCameraStatus.opening, facing: lease.facing, camera: cam, generation: state.generation + 1);
    try {
      await cam.initialize();
    } on CameraUnavailable catch (e) {
      _fail(cam, e);
      return;
    } on Object catch (e) {
      AppLog.warn('camera: open failed (${e.runtimeType})');
      _fail(cam, const CameraUnavailable());
      return;
    }
    if (!identical(state.camera, cam)) {
      await cam.dispose();
      return;
    }
    if (_leases.isEmpty) {
      await _close();
      return;
    }
    state = KycCameraState(status: KycCameraStatus.ready, facing: lease.facing, camera: cam, generation: state.generation);
  }

  /// Releases the open camera and waits until it is gone.
  Future<void> _close() async {
    _disarm();
    final cam = state.camera;
    if (cam != null || state.status != KycCameraStatus.closed) {
      state = KycCameraState(generation: state.generation + 1);
    }
    if (identical(_owned, cam)) _owned = null;
    await cam?.dispose();
    await _releasing;
  }

  void _fail(CaptureCamera cam, CameraUnavailable error) {
    _disarm();
    if (identical(_owned, cam)) _owned = null;
    if (identical(state.camera, cam)) {
      state = KycCameraState(status: KycCameraStatus.failed, facing: state.facing, error: error, generation: state.generation + 1);
    }
    final previous = _releasing;
    _releasing = Future.wait([previous, cam.dispose()]).then((_) {}, onError: (Object _) {});
  }

  void _scheduleCloseWhenIdle() {
    if (_closeScheduled) return;
    _closeScheduled = true;
    SchedulerBinding.instance.addPostFrameCallback((_) {
      _closeScheduled = false;
      if (_leases.isEmpty) unawaited(_enqueue(_close));
    });
    SchedulerBinding.instance.scheduleFrame();
  }

  // --- no-frames watchdog -------------------------------------------------

  void _arm() {
    _watchdog?.cancel();
    _watchdog = Timer(noFramesLimit, _stalled);
  }

  /// Every raw preview frame proves the camera is alive.
  void _kick() {
    if (_watchdog != null) _arm();
  }

  void _disarm() {
    _watchdog?.cancel();
    _watchdog = null;
  }

  void _stalled() {
    _watchdog = null;
    final cam = state.camera;
    if (state.status != KycCameraStatus.ready || cam == null) return;
    AppLog.warn('camera: no preview frames for ${noFramesLimit.inSeconds} s');
    unawaited(_enqueue(() async => _fail(cam, const CameraUnavailable())));
  }
}
