import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:camera/camera.dart';
import 'package:citypulse_mobile/core/media/image_quality.dart';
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
  Future<void> startFrames(FutureOr<void> Function(CameraFrame frame) onFrame, {Duration minInterval});
  Future<void> stopFrames();

  /// Takes a still. Returns the file path (in the app's cache folder).
  Future<String> takePicture();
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
  bool _busy = false;
  DateTime _last = DateTime.fromMillisecondsSinceEpoch(0);

  @override
  Future<void> initialize() async {
    try {
      final cameras = await availableCameras();
      final want = facing == CameraFacing.front ? CameraLensDirection.front : CameraLensDirection.back;
      final description = cameras.where((c) => c.lensDirection == want).firstOrNull ?? cameras.firstOrNull;
      if (description == null) throw const CameraUnavailable();
      final controller = CameraController(
        description,
        // ID text needs detail; the selfie needs speed for face detection.
        facing == CameraFacing.back ? ResolutionPreset.veryHigh : ResolutionPreset.high,
        enableAudio: false,
        imageFormatGroup: Platform.isAndroid ? ImageFormatGroup.nv21 : ImageFormatGroup.bgra8888,
      );
      _controller = controller;
      await controller.initialize();
      await controller.lockCaptureOrientation(DeviceOrientation.portraitUp);
    } on CameraException catch (e) {
      throw CameraUnavailable(denied: e.code.contains('AccessDenied') || e.code.contains('Restricted'));
    }
  }

  @override
  Widget buildPreview() {
    final c = _controller;
    return c == null || !c.value.isInitialized ? const SizedBox.expand() : CameraPreview(c);
  }

  @override
  Future<void> startFrames(
    FutureOr<void> Function(CameraFrame frame) onFrame, {
    Duration minInterval = const Duration(milliseconds: 120),
  }) async {
    final c = _controller;
    if (c == null || c.value.isStreamingImages) return;
    await c.startImageStream((image) async {
      final now = DateTime.now().toUtc();
      if (_busy || now.difference(_last) < minInterval) return;
      _busy = true;
      _last = now;
      try {
        await onFrame(_toFrame(image, c.description.sensorOrientation, now));
      } on Object catch (_) {
        // A bad frame is skipped; the next one is analysed.
      } finally {
        _busy = false;
      }
    });
  }

  static CameraFrame _toFrame(CameraImage image, int rotation, DateTime at) {
    final plane = image.planes.first;
    final nv21 = image.format.group != ImageFormatGroup.bgra8888;
    final LumaImage luma;
    if (nv21) {
      luma = LumaImage.downscale(plane.bytes, width: image.width, height: image.height, rowStride: plane.bytesPerRow);
    } else {
      final small = _bgraToRgbaSample(plane.bytes, image.width, image.height, plane.bytesPerRow);
      luma = small;
    }
    return CameraFrame(
      width: image.width,
      height: image.height,
      bytesPerRow: plane.bytesPerRow,
      bytes: nv21 ? image.planes.map((p) => p.bytes).fold(BytesBuilder(copy: false), (b, p) => b..add(p)).takeBytes() : plane.bytes,
      luma: luma,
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
    final c = _controller;
    if (c != null && c.value.isStreamingImages) await c.stopImageStream();
  }

  @override
  Future<String> takePicture() async {
    final c = _controller;
    if (c == null) throw const CameraUnavailable();
    await stopFrames();
    try {
      return (await c.takePicture()).path;
    } on CameraException catch (_) {
      throw const CameraUnavailable();
    }
  }

  @override
  Future<void> dispose() async {
    final c = _controller;
    _controller = null;
    await c?.dispose();
  }
}
