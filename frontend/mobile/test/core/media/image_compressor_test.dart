import 'dart:typed_data';

import 'package:citypulse_mobile/core/media/image_compressor.dart';
import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../features/onboarding/kyc/kyc_fakes.dart';

/// Limit (reported in P2-05 §6): `flutter_image_compress` is a platform
/// plugin and cannot run under `flutter test`. These tests check the call the
/// app makes (target size, quality 80, JPEG, EXIF dropped, upright) and the
/// pure-Dart EXIF guard on the output. The real compression is checked live.
void main() {
  late List<Map<String, Object>> calls;
  late Uint8List output;

  setUp(() {
    calls = [];
    output = Fixtures.jpeg();
  });

  ImageCompressor compressor() => ImageCompressor(
    compress:
        (
          path, {
          required minWidth,
          required minHeight,
          required quality,
          required format,
          required keepExif,
          required autoCorrectionAngle,
        }) async {
          calls.add({
            'minWidth': minWidth,
            'minHeight': minHeight,
            'quality': quality,
            'format': format,
            'keepExif': keepExif,
            'autoCorrectionAngle': autoCorrectionAngle,
          });
          return output;
        },
  );

  /// The plugin's scale rule (flutter_image_compress README), to check the
  /// resulting size: `max(1, min(w / minWidth, h / minHeight))`.
  (int, int) pluginOutput(int w, int h, int minW, int minH) {
    final scale = [
      1.0,
      [w / minW, h / minH].reduce((a, b) => a < b ? a : b),
    ].reduce((a, b) => a > b ? a : b);
    return ((w / scale).floor(), (h / scale).floor());
  }

  test('asks for JPEG quality 80, EXIF dropped, EXIF rotation applied', () async {
    await compressor().compressFile('/cache/kyc/a.jpg', width: 4000, height: 3000);
    expect(calls.single, containsPair('quality', 80));
    expect(calls.single, containsPair('format', CompressFormat.jpeg));
    expect(calls.single, containsPair('keepExif', false));
    expect(calls.single, containsPair('autoCorrectionAngle', true));
  });

  for (final (w, h) in [(4000, 3000), (3000, 4000), (4000, 2000), (1920, 1080), (4032, 1816), (1080, 1920)]) {
    test('$w × $h → fits inside 1920 × 1080 (either orientation), aspect kept', () async {
      await compressor().compressFile('/x.jpg', width: w, height: h);
      final side = calls.single['minWidth']! as int;
      expect(calls.single['minHeight'], side);
      final (ow, oh) = pluginOutput(w, h, side, side);
      final long = ow > oh ? ow : oh;
      final short = ow > oh ? oh : ow;
      expect(long, lessThanOrEqualTo(1920));
      expect(short, lessThanOrEqualTo(1080));
      expect((ow / oh - w / h).abs(), lessThan(0.01));
    });
  }

  test('P3-03: the civic size loop can lower the JPEG quality (70, 60); EXIF still dropped', () async {
    await compressor().compressFile('/x.jpg', width: 4000, height: 3000, jpegQuality: 60);
    expect(calls.single, containsPair('quality', 60));
    expect(calls.single, containsPair('keepExif', false));
  });

  test('a small image is never upscaled', () async {
    await compressor().compressFile('/x.jpg', width: 1280, height: 720);
    final side = calls.single['minWidth']! as int;
    expect(pluginOutput(1280, 720, side, side), (1280, 720));
  });

  test('output that still carries EXIF is refused', () async {
    output = Fixtures.jpeg(exif: true);
    await expectLater(compressor().compressFile('/x.jpg', width: 1920, height: 1080), throwsA(isA<ImageCompressionException>()));
  });

  test('no output → ImageCompressionException', () async {
    output = Uint8List(0);
    await expectLater(compressor().compressFile('/x.jpg', width: 1920, height: 1080), throwsA(isA<ImageCompressionException>()));
  });

  test('jpegHasExif finds APP1 Exif and ignores other segments', () {
    expect(jpegHasExif(Fixtures.jpeg(exif: true)), isTrue);
    expect(jpegHasExif(Fixtures.jpeg()), isFalse);
    expect(jpegHasExif(Uint8List.fromList([1, 2, 3])), isFalse);
  });
}
