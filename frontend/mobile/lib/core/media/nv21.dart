import 'dart:typed_data';

import 'package:meta/meta.dart';

/// One plane of a camera frame as the plugin hands it over.
@immutable
class FramePlane {
  const new({required this.bytes, required this.rowStride, this.pixelStride = 1});

  final Uint8List bytes;

  /// Bytes from the start of one row to the start of the next (≥ the row's pixels).
  final int rowStride;

  /// Bytes between two samples of this plane in one row (YUV_420_888 chroma: 1 or 2).
  final int pixelStride;
}

/// Thrown when a frame's planes cannot describe a `width × height` YUV 4:2:0 image.
class FrameFormatError implements Exception {
  const new(this.reason);

  final String reason;

  @override
  String toString() => 'FrameFormatError($reason)';
}

/// Packs a YUV 4:2:0 frame into one tightly packed NV21 buffer
/// (`width × height` Y bytes, then `width × height / 2` interleaved V, U bytes),
/// the only Android byte format ML Kit's `InputImage.fromBytes` reads.
///
/// - **One plane:** the frame is already NV21 (what `camera_android_camerax`
///   delivers for `ImageFormatGroup.nv21`). Returned as is when the rows are
///   packed; rows padded to `rowStride > width` are repacked.
/// - **Three planes:** Y, U, V of a `YUV_420_888` frame. Every plane's
///   `rowStride` and `pixelStride` is honoured; chroma is written V first.
///
/// Odd sizes are rounded up for the chroma rows/columns, as Android does.
Uint8List toNv21({required int width, required int height, required List<FramePlane> planes}) {
  if (width <= 0 || height <= 0) throw FrameFormatError('size ${width}x$height');
  final chromaW = (width + 1) ~/ 2;
  final chromaH = (height + 1) ~/ 2;
  final ySize = width * height;
  final out = Uint8List(ySize + 2 * chromaW * chromaH);

  if (planes.length == 1) {
    final p = planes.single;
    if (p.rowStride < width) throw const FrameFormatError('row stride below width');
    final vuRowBytes = 2 * chromaW;
    if (p.rowStride == width && p.bytes.length >= out.length) {
      return p.bytes.length == out.length ? p.bytes : Uint8List.sublistView(p.bytes, 0, out.length);
    }
    // Padded rows: Y rows, then VU rows, each `rowStride` apart.
    final needed = p.rowStride * (height + chromaH - 1) + vuRowBytes;
    if (p.bytes.length < needed) throw const FrameFormatError('nv21 plane too short');
    for (var y = 0; y < height; y++) {
      out.setRange(y * width, y * width + width, p.bytes, y * p.rowStride);
    }
    final vuStart = p.rowStride * height;
    for (var y = 0; y < chromaH; y++) {
      out.setRange(ySize + y * vuRowBytes, ySize + y * vuRowBytes + vuRowBytes, p.bytes, vuStart + y * p.rowStride);
    }
    return out;
  }

  if (planes.length != 3) throw FrameFormatError('${planes.length} planes');
  final (yp, up, vp) = (planes[0], planes[1], planes[2]);
  if (yp.rowStride < width) throw const FrameFormatError('y row stride below width');
  if (yp.bytes.length < yp.rowStride * (height - 1) + width) throw const FrameFormatError('y plane too short');
  for (final c in [up, vp]) {
    if (c.pixelStride < 1) throw const FrameFormatError('chroma pixel stride');
    if (c.bytes.length < c.rowStride * (chromaH - 1) + c.pixelStride * (chromaW - 1) + 1) {
      throw const FrameFormatError('chroma plane too short');
    }
  }
  for (var y = 0; y < height; y++) {
    out.setRange(y * width, y * width + width, yp.bytes, y * yp.rowStride);
  }
  var o = ySize;
  for (var y = 0; y < chromaH; y++) {
    final vRow = y * vp.rowStride;
    final uRow = y * up.rowStride;
    for (var x = 0; x < chromaW; x++) {
      out[o++] = vp.bytes[vRow + x * vp.pixelStride];
      out[o++] = up.bytes[uRow + x * up.pixelStride];
    }
  }
  return out;
}
