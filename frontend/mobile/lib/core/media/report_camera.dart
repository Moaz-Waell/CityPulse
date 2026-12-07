import 'dart:async';

import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:flutter/scheduler.dart';
import 'package:material_ui/material_ui.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'report_camera.g.dart';

enum ReportCameraStatus { closed, opening, ready, failed }

/// The report flow's one camera (P3-03 R2).
@immutable
class ReportCameraState {
  const new({this.status = ReportCameraStatus.closed, this.facing, this.camera, this.error, this.generation = 0});

  final ReportCameraStatus status;
  final CameraFacing? facing;

  /// Set while [ReportCameraStatus.opening] or [ReportCameraStatus.ready].
  final CaptureCamera? camera;

  /// Set when [ReportCameraStatus.failed].
  final CameraUnavailable? error;

  /// Changes whenever a camera is opened or closed.
  final int generation;

  /// The camera when it is open on [facing], else `null`.
  CaptureCamera? readyFor(CameraFacing facing) => status == ReportCameraStatus.ready && this.facing == facing ? camera : null;

  @override
  String toString() => 'ReportCameraState($status, $facing, gen $generation)';
}

/// A screen's claim on the camera. The newest lease is the active one: only
/// it may take a picture.
final class ReportCameraLease {
  new(this.facing);

  final CameraFacing facing;
}

/// Owns the camera for a civic photo flow. **Copied from `KycCamera`**
/// (P2-05 camera rules; the KYC code is not refactored, P3-03 §3.1) without
/// the frame stream and its watchdog, which still photos do not need:
///
/// - one controller for the whole flow: all three report photos are taken on
///   the same open camera; a screen that replaces another takes it over;
/// - opening and closing run one at a time; switching lens **awaits** the old
///   controller's `dispose()` before the new one opens;
/// - when no screen holds a lease after a frame, the camera is closed;
/// - app lifecycle as the `camera` docs say: release on `inactive`, reopen on
///   `resumed` (only an open camera is released, so the permission dialog,
///   which also makes the app inactive, does not loop).
///
/// ```dart
/// final lease = ref.read(reportCameraProvider.notifier).acquire(CameraFacing.back);
/// final path = await ref.read(reportCameraProvider.notifier).takePicture(lease);
/// ref.read(reportCameraProvider.notifier).release(lease); // in dispose()
/// ```
@Riverpod(keepAlive: true)
class ReportCamera extends _$ReportCamera with WidgetsBindingObserver {
  final List<ReportCameraLease> _leases = [];
  Future<void> _tail = Future.value();
  bool _closeScheduled = false;

  // A failed camera's release, awaited before the next camera opens.
  Future<void> _releasing = Future.value();

  // The camera this notifier created and has not released yet.
  CaptureCamera? _owned;

  bool _reopenOnResume = false;
  bool _hidden = false;

  @override
  ReportCameraState build() {
    WidgetsBinding.instance.addObserver(this);
    ref.onDispose(() {
      WidgetsBinding.instance.removeObserver(this);
      final cam = _owned;
      _owned = null;
      if (cam != null) unawaited(cam.dispose());
    });
    return const ReportCameraState();
  }

  /// Claims the camera on [facing] and opens it (or keeps the open one).
  /// Call [release] with the returned lease when the screen goes away.
  ReportCameraLease acquire([CameraFacing facing = CameraFacing.back]) {
    final lease = ReportCameraLease(facing);
    _leases.add(lease);
    unawaited(_enqueue(() => _open(lease)));
    return lease;
  }

  /// Drops [lease]. The camera closes after the current frame if nobody
  /// claimed it again.
  void release(ReportCameraLease lease) {
    _leases.remove(lease);
    if (_leases.isEmpty) _scheduleCloseWhenIdle();
  }

  /// Closes and reopens the camera for the active lease ("Try again").
  Future<void> retry() => _enqueue(() async {
    await _close();
    if (_leases.isNotEmpty) await _open(_leases.last);
  });

  /// Takes a still on the open camera; returns its cache path.
  /// Throws [CameraUnavailable] if [lease] is not active or the camera is not open.
  Future<String> takePicture(ReportCameraLease lease) async {
    final cam = _isActive(lease) ? state.readyFor(lease.facing) : null;
    if (cam == null) throw const CameraUnavailable();
    return await cam.takePicture();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    switch (state) {
      case AppLifecycleState.inactive:
        if (this.state.status != ReportCameraStatus.ready) return;
        _reopenOnResume = true;
        unawaited(_enqueue(_close));
      case AppLifecycleState.hidden || AppLifecycleState.paused:
        if (_leases.isNotEmpty) _hidden = true;
      case AppLifecycleState.resumed:
        final retryFailed = _hidden && this.state.status == ReportCameraStatus.failed;
        final reopen = _reopenOnResume || retryFailed;
        _reopenOnResume = false;
        _hidden = false;
        if (reopen && _leases.isNotEmpty) unawaited(retry());
      case AppLifecycleState.detached:
        return;
    }
  }

  bool _isActive(ReportCameraLease lease) => _leases.isNotEmpty && identical(_leases.last, lease);

  Future<void> _enqueue(Future<void> Function() op) {
    final result = _tail.then((_) => op());
    _tail = result.then((_) {}, onError: (Object _) {});
    return result;
  }

  Future<void> _open(ReportCameraLease lease) async {
    if (!_isActive(lease)) return;
    if (state.readyFor(lease.facing) != null) return; // shared by the next screen
    await _close(); // other lens: wait until it is fully released
    if (!_isActive(lease)) return;
    final cam = ref.read(captureCameraFactoryProvider)(lease.facing);
    _owned = cam;
    state = ReportCameraState(status: ReportCameraStatus.opening, facing: lease.facing, camera: cam, generation: state.generation + 1);
    try {
      await cam.initialize();
    } on CameraUnavailable catch (e) {
      _fail(cam, e);
      return;
    } on Object catch (e) {
      AppLog.warn('report camera: open failed (${e.runtimeType})');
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
    state = ReportCameraState(status: ReportCameraStatus.ready, facing: lease.facing, camera: cam, generation: state.generation);
  }

  Future<void> _close() async {
    final cam = state.camera;
    if (cam != null || state.status != ReportCameraStatus.closed) {
      state = ReportCameraState(generation: state.generation + 1);
    }
    if (identical(_owned, cam)) _owned = null;
    await cam?.dispose();
    await _releasing;
  }

  void _fail(CaptureCamera cam, CameraUnavailable error) {
    if (identical(_owned, cam)) _owned = null;
    if (identical(state.camera, cam)) {
      state = ReportCameraState(status: ReportCameraStatus.failed, facing: state.facing, error: error, generation: state.generation + 1);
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
}
