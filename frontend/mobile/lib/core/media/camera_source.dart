import 'dart:async';
import 'dart:io';

import 'package:camera/camera.dart';
import 'package:citypulse_mobile/core/media/image_quality.dart';
import 'package:citypulse_mobile/core/media/nv21.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'camera_source.g.dart';

enum CameraFacing { back, front }

/// One analysed preview frame.
@immutable
class CameraFrame {
  const new({
    required this.width,
    required this.height,
    required this.bytesPerRow,
    required this.bytes,
    required this.luma,
    required this.rotationDegrees,
    required this.at,
    this.nv21 = true,
  });

  final int width;
  final int height;
  final int bytesPerRow;

  /// Raw frame bytes (Android: NV21, iOS: BGRA) for ML Kit. Never stored or logged.
  final Uint8List bytes;

  /// 160 px grayscale copy for the quality checks.
  final LumaImage luma;

  /// Sensor orientation (ML Kit input rotation).
  final int rotationDegrees;
  final DateTime at;
  final bool nv21;
}

class CameraUnavailable implements Exception {
  const new({this.denied = false});

  /// The user refused the camera permission.
  final bool denied;

  @override
  String toString() => 'CameraUnavailable(denied: $denied)';
}

/// The camera as the guided-capture screens use it. Behind an interface so
/// widget tests run with a fake (no plugin, no device).
abstract interface class CaptureCamera {
  CameraFacing get facing;

  /// Throws [CameraUnavailable].
  Future<void> initialize();

  Widget buildPreview();

  /// Frames are throttled to about [minInterval] and dropped while the
  /// previous one is still being handled (keeps the preview smooth).
  /// Calling it again while frames run swaps the handler (one camera can
  /// serve several screens). [onRawFrame] is called for every frame the
  /// camera delivers, before throttling (a "preview is alive" signal).
  Future<void> startFrames(FutureOr<void> Function(CameraFrame frame) onFrame, {Duration minInterval, void Function()? onRawFrame});
  Future<void> stopFrames();

  /// Takes a still. Returns the file path (in the app's cache folder).
  /// Throws [CameraUnavailable] when the camera is closed or fails.
  Future<String> takePicture();

  /// Releases the camera. Safe to call more than once.
  Future<void> dispose();
}

typedef CaptureCameraFactory = CaptureCamera Function(CameraFacing facing);

@riverpod
CaptureCameraFactory captureCameraFactory(Ref ref) => PluginCaptureCamera.new;

/// `camera` 0.12 implementation (CameraX on Android).
class PluginCaptureCamera implements CaptureCamera {
  new(this.facing);

  @override
  final CameraFacing facing;

  CameraController? _controller;
  bool _disposed = false;
  bool _busy = false;
  DateTime _last = DateTime.fromMillisecondsSinceEpoch(0);

  // The running stream's handler; swapped by startFrames, cleared by stopFrames.
  FutureOr<void> Function(CameraFrame frame)? _onFrame;
  void Function()? _onRawFrame;
  Duration _minInterval = const Duration(milliseconds: 120);

  // Bumped by startFrames/stopFrames: a handler from an older stream never
  // clears the busy flag of a newer one.
  int _streamGen = 0;

  // One "frame failed" line per stream (class name only, CLAUDE.md §1.5).
  bool _frameErrorLogged = false;

  /// The controller, only while it is ours, not disposed and initialised.
  /// Every controller call goes through this check: a disposed controller
  /// throws a FlutterError (not a CameraException) when used.
  CameraController? get _live {
    final c = _controller;
    return !_disposed && c != null && c.value.isInitialized ? c : null;
  }

  @override
  Future<void> initialize() async {
    if (_disposed) throw const CameraUnavailable();
    try {
      final cameras = await availableCameras();
      final want = facing == CameraFacing.front ? CameraLensDirection.front : CameraLensDirection.back;
      final description = cameras.where((c) => c.lensDirection == want).firstOrNull ?? cameras.firstOrNull;
      if (description == null || _disposed) throw const CameraUnavailable();
      final controller = CameraController(
        description,
        // ID text needs detail; the selfie needs speed for face detection.
        facing == CameraFacing.back ? ResolutionPreset.veryHigh : ResolutionPreset.high,
        enableAudio: false,
        imageFormatGroup: Platform.isAndroid ? ImageFormatGroup.nv21 : ImageFormatGroup.bgra8888,
      );
      _controller = controller;
      await controller.initialize();
      // dispose() may have run while initialize was pending.
      if (_live != controller) throw const CameraUnavailable();
      await controller.lockCaptureOrientation(DeviceOrientation.portraitUp);
      if (_live != controller) throw const CameraUnavailable();
    } on CameraException catch (e) {
      throw CameraUnavailable(denied: e.code.contains('AccessDenied') || e.code.contains('Restricted'));
    }
  }

  @override
  Widget buildPreview() {
    final c = _live;
    return c == null ? const SizedBox.expand() : CameraPreview(c);
  }

  @override
  Future<void> startFrames(
    FutureOr<void> Function(CameraFrame frame) onFrame, {
    Duration minInterval = const Duration(milliseconds: 120),
    void Function()? onRawFrame,
  }) async {
    _onFrame = onFrame;
    _onRawFrame = onRawFrame;
    _minInterval = minInterval;
    // A new handler starts clean, even if the previous one never returned.
    _streamGen++;
    _busy = false;
    _frameErrorLogged = false;
    final c = _live;
    if (c == null || c.value.isStreamingImages) return;
    try {
      await c.startImageStream((image) => _handle(c, image));
    } on CameraException catch (_) {
      throw const CameraUnavailable();
    }
  }

  Future<void> _handle(CameraController c, CameraImage image) async {
    if (_live != c) return;
    _onRawFrame?.call();
    final handler = _onFrame;
    final now = DateTime.now().toUtc();
    if (handler == null || _busy || now.difference(_last) < _minInterval) return;
    _busy = true;
    _last = now;
    final gen = _streamGen;
    try {
      await handler(_toFrame(image, c.description.sensorOrientation, now));
    } on Object catch (e) {
      // A bad frame is skipped; the next one is analysed.
      if (!_frameErrorLogged) {
        _frameErrorLogged = true;
        AppLog.warn('camera: frame skipped (${e.runtimeType})');
      }
    } finally {
      // Only the stream that set it clears it (a restart may have reset it).
      if (gen == _streamGen) _busy = false;
    }
  }

  static CameraFrame _toFrame(CameraImage image, int rotation, DateTime at) {
    final plane = image.planes.first;
    final nv21 = image.format.group != ImageFormatGroup.bgra8888;
    final LumaImage luma;
    final Uint8List bytes;
    if (nv21) {
      luma = LumaImage.downscale(plane.bytes, width: image.width, height: image.height, rowStride: plane.bytesPerRow);
      bytes = toNv21(
        width: image.width,
        height: image.height,
        planes: [for (final p in image.planes) FramePlane(bytes: p.bytes, rowStride: p.bytesPerRow, pixelStride: p.bytesPerPixel ?? 1)],
      );
    } else {
      luma = _bgraToRgbaSample(plane.bytes, image.width, image.height, plane.bytesPerRow);
      bytes = plane.bytes;
    }
    return CameraFrame(
      width: image.width,
      height: image.height,
      // NV21 from toNv21 is tightly packed.
      bytesPerRow: nv21 ? image.width : plane.bytesPerRow,
      bytes: bytes,
      luma: luma,
      // Capture is locked to portraitUp, so ML Kit's rotation is the sensor
      // orientation for both lenses (google_mlkit_commons README formula).
      rotationDegrees: rotation,
      at: at,
      nv21: nv21,
    );
  }

  static LumaImage _bgraToRgbaSample(Uint8List bgra, int width, int height, int stride) {
    final gray = Uint8List(width * height);
    for (var y = 0; y < height; y++) {
      for (var x = 0; x < width; x++) {
        final p = y * stride + x * 4;
        gray[y * width + x] = (bgra[p + 2] * 299 + bgra[p + 1] * 587 + bgra[p] * 114) ~/ 1000;
      }
    }
    return LumaImage.downscale(gray, width: width, height: height);
  }

  @override
  Future<void> stopFrames() async {
    _onFrame = null;
    _onRawFrame = null;
    _streamGen++;
    _busy = false;
    final c = _live;
    if (c == null || !c.value.isStreamingImages) return;
    try {
      await c.stopImageStream();
    } on CameraException catch (_) {
      // Already stopped by the platform; nothing to release.
    }
  }

  @override
  Future<String> takePicture() async {
    await stopFrames();
    final c = _live;
    if (c == null) throw const CameraUnavailable();
    try {
      final file = await c.takePicture();
      if (_live != c) throw const CameraUnavailable();
      return file.path;
    } on CameraException catch (_) {
      throw const CameraUnavailable();
    }
  }

  @override
  Future<void> dispose() async {
    if (_disposed) return;
    _disposed = true;
    _onFrame = null;
    _onRawFrame = null;
    final c = _controller;
    _controller = null;
    await c?.dispose();
  }
}
