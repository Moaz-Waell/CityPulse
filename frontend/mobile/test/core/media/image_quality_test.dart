import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:citypulse_mobile/core/media/guided_capture.dart';
import 'package:citypulse_mobile/core/media/image_quality.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../features/onboarding/kyc/kyc_fakes.dart';

/// Encodes a synthetic grey image as PNG with the engine (no fixture files).
Future<Uint8List> _png(LumaImage luma, {int scale = 1}) async {
  final w = luma.width * scale;
  final h = luma.height * scale;
  final rgba = Uint8List(w * h * 4);
  for (var y = 0; y < h; y++) {
    for (var x = 0; x < w; x++) {
      final v = luma.pixels[(y ~/ scale) * luma.width + (x ~/ scale)];
      final p = (y * w + x) * 4;
      rgba
        ..[p] = v
        ..[p + 1] = v
        ..[p + 2] = v
        ..[p + 3] = 255;
    }
  }
  final buffer = await ui.ImmutableBuffer.fromUint8List(rgba);
  final descriptor = ui.ImageDescriptor.raw(buffer, width: w, height: h, pixelFormat: ui.PixelFormat.rgba8888);
  final codec = await descriptor.instantiateCodec();
  final image = (await codec.getNextFrame()).image;
  final data = await image.toByteData(format: ui.ImageByteFormat.png);
  return data!.buffer.asUint8List();
}

void main() {
  group('preview-frame checks (R2)', () {
    test('OK fixture passes once a previous steady frame exists', () {
      final ok = Fixtures.sharp();
      expect(checkFrame(ok), QualityIssue.notSteady, reason: 'no previous frame yet');
      expect(checkFrame(ok, previous: ok), isNull);
    });

    test('dark fixture → too dark', () => expect(checkFrame(Fixtures.dark(), previous: Fixtures.dark()), QualityIssue.tooDark));

    test('blurry fixture → too blurry', () => expect(checkFrame(Fixtures.blurry(), previous: Fixtures.blurry()), QualityIssue.tooBlurry));

    test('a moving frame → hold steady', () {
      final a = Fixtures.sharp();
      final b = Fixtures.sharp(lo: 190, hi: 70); // pattern shifted: every pixel changed
      expect(checkFrame(b, previous: a), QualityIssue.notSteady);
    });

    test('metrics: mean, sharpness and motion are ordered as expected', () {
      expect(Fixtures.dark().mean, lessThan(50));
      expect(Fixtures.sharp().sharpness, greaterThan(Fixtures.blurry().sharpness * 100));
      expect(Fixtures.sharp().motionFrom(Fixtures.sharp()), 0);
      expect(Fixtures.sharp().motionFrom(LumaImage(1, 1, Uint8List(1))), isNull);
    });

    test('downscale handles row padding (stride) and keeps the long side ≤ maxSide', () {
      const w = 640;
      const h = 480;
      const stride = 704;
      final plane = Uint8List(stride * h);
      for (var y = 0; y < h; y++) {
        for (var x = 0; x < stride; x++) {
          plane[y * stride + x] = x < w ? 120 : 255; // padding is bright: must be ignored
        }
      }
      final small = LumaImage.downscale(plane, width: w, height: h, rowStride: stride);
      expect(small.width, lessThanOrEqualTo(160));
      expect(small.height, lessThanOrEqualTo(160));
      expect(small.pixels.toSet(), {120});
    });
  });

  group('still check (R3)', () {
    test('long side < 1280 px → too small', () {
      expect(checkStill(width: 1279, height: 720, sample: Fixtures.sharp()), QualityIssue.tooSmall);
      expect(checkStill(width: 720, height: 1280, sample: Fixtures.sharp()), isNull);
    });

    test('dark / blurry stills are refused, OK is kept', () {
      expect(checkStill(width: 1920, height: 1080, sample: Fixtures.dark()), QualityIssue.tooDark);
      expect(checkStill(width: 1920, height: 1080, sample: Fixtures.blurry()), QualityIssue.tooBlurry);
      expect(checkStill(width: 1920, height: 1080, sample: Fixtures.sharp()), isNull);
    });

    testWidgets('decodeStill reads the real size and a ≤160 px sample from encoded bytes', (tester) async {
      await tester.runAsync(() async {
        final ok = await decodeStill(await _png(Fixtures.sharp(size: 80, cell: 2), scale: 4));
        expect((ok.width, ok.height), (320, 320));
        expect(ok.sample.width, 160);
        expect(checkStill(width: 1920, height: 1080, sample: ok.sample), isNull);

        final dark = await decodeStill(await _png(Fixtures.dark(size: 80), scale: 2));
        expect(checkStill(width: 1920, height: 1080, sample: dark.sample), QualityIssue.tooDark);

        final blurry = await decodeStill(await _png(Fixtures.blurry(size: 80), scale: 2));
        expect(checkStill(width: 1920, height: 1080, sample: blurry.sample), QualityIssue.tooBlurry);
      });
    });
  });

  group('auto-capture after 600 ms steady (R2)', () {
    final t0 = DateTime.utc(2026, 12, 6, 12);
    DateTime at(int ms) => t0.add(Duration(milliseconds: ms));

    test('captures only after the checks passed for 600 ms', () {
      final tracker = GuidedQualityTracker();
      final ok = Fixtures.sharp();
      expect(tracker.onFrame(ok, at(0)).issue, QualityIssue.notSteady);
      expect(tracker.onFrame(ok, at(100)).capture, isFalse);
      expect(tracker.onFrame(ok, at(500)).capture, isFalse);
      final r = tracker.onFrame(ok, at(700));
      expect(r.issue, isNull);
      expect(r.capture, isTrue);
    });

    test('a bad frame restarts the 600 ms', () {
      final tracker = GuidedQualityTracker();
      final ok = Fixtures.sharp();
      tracker
        ..onFrame(ok, at(0))
        ..onFrame(ok, at(100))
        ..onFrame(Fixtures.dark(), at(400));
      expect(tracker.onFrame(ok, at(500)).capture, isFalse, reason: 'first frame after dark has no steady previous');
      expect(tracker.onFrame(ok, at(600)).capture, isFalse);
      expect(tracker.onFrame(ok, at(1200)).capture, isTrue);
    });
  });
}
