import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:meta/meta.dart';

/// A small 8-bit grayscale image (row-major, no padding).
@immutable
class LumaImage {
  const new(this.width, this.height, this.pixels) : assert(pixels.length == width * height, 'pixels must be width × height');

  /// Area-average downscale of a luma plane (e.g. the camera's Y plane, which
  /// may have row padding: [rowStride] ≥ [width]) so its long side is at most
  /// [maxSide]. Checks run on this, never on the full frame (P2-05 R2).
  factory downscale(Uint8List plane, {required int width, required int height, int? rowStride, int maxSide = 160}) {
    final stride = rowStride ?? width;
    final step = ((width > height ? width : height) / maxSide).ceil().clamp(1, 1 << 16);
    final w = width ~/ step;
    final h = height ~/ step;
    final out = Uint8List(w * h);
    final area = step * step;
    for (var y = 0; y < h; y++) {
      for (var x = 0; x < w; x++) {
        var sum = 0;
        for (var dy = 0; dy < step; dy++) {
          final row = (y * step + dy) * stride + x * step;
          for (var dx = 0; dx < step; dx++) {
            sum += plane[row + dx];
          }
        }
        out[y * w + x] = sum ~/ area;
      }
    }
    return LumaImage(w, h, out);
  }

  /// Luma from RGBA bytes (ITU-R BT.601 weights).
  factory fromRgba(Uint8List rgba, int width, int height) {
    final out = Uint8List(width * height);
    for (var i = 0, p = 0; i < out.length; i++, p += 4) {
      out[i] = (rgba[p] * 299 + rgba[p + 1] * 587 + rgba[p + 2] * 114) ~/ 1000;
    }
    return LumaImage(width, height, out);
  }

  final int width;
  final int height;
  final Uint8List pixels;

  /// Mean luminance 0–255.
  double get mean {
    if (pixels.isEmpty) return 0;
    var sum = 0;
    for (final p in pixels) {
      sum += p;
    }
    return sum / pixels.length;
  }

  /// Sharpness: variance of the 4-neighbour Laplacian. Low = blurry.
  double get sharpness {
    if (width < 3 || height < 3) return 0;
    var n = 0;
    var sum = 0.0;
    var sumSq = 0.0;
    for (var y = 1; y < height - 1; y++) {
      for (var x = 1; x < width - 1; x++) {
        final i = y * width + x;
        final lap = 4 * pixels[i] - pixels[i - 1] - pixels[i + 1] - pixels[i - width] - pixels[i + width];
        sum += lap;
        sumSq += lap * lap;
        n++;
      }
    }
    final m = sum / n;
    return sumSq / n - m * m;
  }

  /// Mean absolute difference to [other] (same size), 0–255. `null` if sizes differ.
  double? motionFrom(LumaImage other) {
    if (other.width != width || other.height != height || pixels.isEmpty) return null;
    var sum = 0;
    for (var i = 0; i < pixels.length; i++) {
      final d = pixels[i] - other.pixels[i];
      sum += d < 0 ? -d : d;
    }
    return sum / pixels.length;
  }
}

/// Why a frame or still is not good enough.
enum QualityIssue { tooSmall, tooDark, tooBlurry, notSteady }

/// Thresholds for the simple checks (P2-05 R2/R3). Measured on the 160 px
/// downscale; tuned on the emulator webcam and a mid-range phone.
@immutable
class QualityThresholds {
  const new({this.minMean = 50, this.minSharpness = 40, this.maxMotion = 6, this.minLongSide = 1280});

  final double minMean;
  final double minSharpness;
  final double maxMotion;

  /// Stills only: the camera's long side in pixels.
  final int minLongSide;
}

/// Preview-frame check: dark → blurry → moving (first failure wins).
QualityIssue? checkFrame(LumaImage frame, {LumaImage? previous, QualityThresholds t = const QualityThresholds()}) {
  if (frame.mean < t.minMean) return QualityIssue.tooDark;
  if (frame.sharpness < t.minSharpness) return QualityIssue.tooBlurry;
  final motion = previous == null ? null : frame.motionFrom(previous);
  if (motion == null || motion > t.maxMotion) return QualityIssue.notSteady;
  return null;
}

/// Still check after capture (R3): size → dark → blurry.
QualityIssue? checkStill({
  required int width,
  required int height,
  required LumaImage sample,
  QualityThresholds t = const QualityThresholds(),
}) {
  if ((width > height ? width : height) < t.minLongSide) return QualityIssue.tooSmall;
  if (sample.mean < t.minMean) return QualityIssue.tooDark;
  if (sample.sharpness < t.minSharpness) return QualityIssue.tooBlurry;
  return null;
}

/// A decoded still: its real size and a 160 px luma sample for [checkStill].
@immutable
class DecodedStill {
  const new({required this.width, required this.height, required this.sample});

  final int width;
  final int height;
  final LumaImage sample;
}

/// Decodes [bytes] (JPEG/PNG) with the engine's codec: once for the size,
/// once downscaled for the luma sample. Never logs anything about the image.
Future<DecodedStill> decodeStill(Uint8List bytes, {int sampleSide = 160}) async {
  final buffer = await ui.ImmutableBuffer.fromUint8List(bytes);
  final descriptor = await ui.ImageDescriptor.encoded(buffer);
  final width = descriptor.width;
  final height = descriptor.height;
  final landscape = width >= height;
  final codec = await descriptor.instantiateCodec(targetWidth: landscape ? sampleSide : null, targetHeight: landscape ? null : sampleSide);
  try {
    final frame = await codec.getNextFrame();
    final image = frame.image;
    try {
      final data = await image.toByteData();
      if (data == null) throw const FormatException('image could not be read');
      return DecodedStill(width: width, height: height, sample: LumaImage.fromRgba(data.buffer.asUint8List(), image.width, image.height));
    } finally {
      image.dispose();
    }
  } finally {
    codec.dispose();
    descriptor.dispose();
    buffer.dispose();
  }
}

/// Tracks "checks passed for [steadyFor]" for auto-capture (600 ms, R2).
class SteadyTimer {
  new({this.steadyFor = const Duration(milliseconds: 600)});

  final Duration steadyFor;
  DateTime? _since;

  /// Feed each analysed frame; returns `true` once the checks have passed
  /// continuously for [steadyFor].
  bool update({required bool passing, required DateTime at}) {
    if (!passing) {
      _since = null;
      return false;
    }
    _since ??= at;
    return at.difference(_since!) >= steadyFor;
  }

  void reset() => _since = null;
}
