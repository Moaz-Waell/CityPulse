import 'dart:typed_data';

import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'image_compressor.g.dart';

/// The plugin call, injectable for tests (`flutter_image_compress` cannot run
/// under `flutter test`).
typedef CompressFileCall = Future<Uint8List?> Function(
  String path, {
  required int minWidth,
  required int minHeight,
  required int quality,
  required CompressFormat format,
  required bool keepExif,
  required bool autoCorrectionAngle,
});

Future<Uint8List?> _plugin(
  String path, {
  required int minWidth,
  required int minHeight,
  required int quality,
  required CompressFormat format,
  required bool keepExif,
  required bool autoCorrectionAngle,
}) => FlutterImageCompress.compressWithFile(
  path,
  minWidth: minWidth,
  minHeight: minHeight,
  quality: quality,
  format: format,
  keepExif: keepExif,
  autoCorrectionAngle: autoCorrectionAngle,
);

class ImageCompressionException implements Exception {
  const new(this.reason);

  final String reason;

  @override
  String toString() => 'ImageCompressionException($reason)';
}

/// Upload compression (CLAUDE.md §7.2, P2-05 R3): fit inside 1920 × 1080
/// (either orientation), JPEG quality 80, EXIF/GPS stripped, upright.
class ImageCompressor {
  new({CompressFileCall? compress}) : _compress = compress ?? _plugin;

  static const maxLongSide = 1920;
  static const maxShortSide = 1080;
  static const quality = 80;

  final CompressFileCall _compress;

  /// The plugin's `minWidth`/`minHeight` are not a bounding box: it scales by
  /// `max(1, min(w / minWidth, h / minHeight))` (README "minWidth and
  /// minHeight"). Passing the **target short side** for both makes that scale
  /// `shortSide / target`, whatever the EXIF orientation of the source.
  static int boundSide(int width, int height) {
    final long = width > height ? width : height;
    final short = width > height ? height : width;
    final scale = [1.0, long / maxLongSide, short / maxShortSide].reduce((a, b) => a > b ? a : b);
    return (short / scale).floor().clamp(1, short);
  }

  /// Compresses the file at [path] whose decoded size is [width] × [height].
  /// [jpegQuality] defaults to [quality] (80); the civic report flow lowers it
  /// to 70 / 60 when a photo is still over 1 MiB (P3-03 R2).
  /// Throws [ImageCompressionException] if the plugin fails or the output
  /// still carries EXIF.
  Future<Uint8List> compressFile(String path, {required int width, required int height, int jpegQuality = quality}) async {
    final side = boundSide(width, height);
    final out = await _compress(
      path,
      minWidth: side,
      minHeight: side,
      quality: jpegQuality,
      format: CompressFormat.jpeg,
      keepExif: false,
      autoCorrectionAngle: true,
    );
    if (out == null || out.isEmpty) throw const ImageCompressionException('no output');
    if (jpegHasExif(out)) throw const ImageCompressionException('exif kept');
    return out;
  }
}

/// `true` when the JPEG has an `APP1 Exif` segment (it may hold GPS).
/// Scans the marker segments up to the start of the image data.
bool jpegHasExif(Uint8List bytes) {
  if (bytes.length < 4 || bytes[0] != 0xFF || bytes[1] != 0xD8) return false;
  var i = 2;
  while (i + 4 <= bytes.length) {
    if (bytes[i] != 0xFF) return false;
    final marker = bytes[i + 1];
    if (marker == 0xD8 || (marker >= 0xD0 && marker <= 0xD7) || marker == 0x01) {
      i += 2;
      continue;
    }
    if (marker == 0xDA || marker == 0xD9) return false; // start of scan / end of image
    final length = (bytes[i + 2] << 8) | bytes[i + 3];
    if (marker == 0xE1 && i + 10 <= bytes.length) {
      const exif = [0x45, 0x78, 0x69, 0x66, 0x00, 0x00]; // "Exif\0\0"
      var match = true;
      for (var k = 0; k < exif.length; k++) {
        if (bytes[i + 4 + k] != exif[k]) match = false;
      }
      if (match) return true;
    }
    i += 2 + length;
  }
  return false;
}

@Riverpod(keepAlive: true)
ImageCompressor imageCompressor(Ref ref) => ImageCompressor();
