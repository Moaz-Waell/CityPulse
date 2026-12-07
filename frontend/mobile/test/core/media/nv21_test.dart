import 'dart:typed_data';

import 'package:citypulse_mobile/core/media/nv21.dart';
import 'package:flutter_test/flutter_test.dart';

/// Synthetic planes only: every byte encodes where it came from, so a wrong
/// stride or a wrong chroma order shows up as a wrong value.
void main() {
  group('toNv21', () {
    test('three YUV_420_888 planes with padded rows (rowStride > width) and pixelStride 2 → packed Y, then V,U interleaved', () {
      const w = 4;
      const h = 4;
      const yStride = 6;
      const cStride = 8;
      // Y: value = 10 * row + col, padding bytes = 0xEE.
      final y = Uint8List(yStride * h)..fillRange(0, yStride * h, 0xEE);
      for (var r = 0; r < h; r++) {
        for (var c = 0; c < w; c++) {
          y[r * yStride + c] = 10 * r + c;
        }
      }
      // U and V: 2 × 2 samples, pixelStride 2 (the odd bytes are the other
      // chroma in a real interleaved buffer; here 0xEE so they must be skipped).
      Uint8List chroma(int base) {
        final p = Uint8List(cStride * 2)..fillRange(0, cStride * 2, 0xEE);
        for (var r = 0; r < 2; r++) {
          for (var c = 0; c < 2; c++) {
            p[r * cStride + c * 2] = base + 10 * r + c;
          }
        }
        return p;
      }

      final out = toNv21(
        width: w,
        height: h,
        planes: [
          FramePlane(bytes: y, rowStride: yStride),
          FramePlane(bytes: chroma(100), rowStride: cStride, pixelStride: 2), // U
          FramePlane(bytes: chroma(200), rowStride: cStride, pixelStride: 2), // V
        ],
      );

      expect(out.length, w * h * 3 ~/ 2);
      expect(out.sublist(0, w * h), [0, 1, 2, 3, 10, 11, 12, 13, 20, 21, 22, 23, 30, 31, 32, 33]);
      expect(out.sublist(w * h), [200, 100, 201, 101, 210, 110, 211, 111], reason: 'NV21 = V first, then U');
      expect(out, isNot(contains(0xEE)), reason: 'no padding byte leaks into the frame');
    });

    test('three planes with pixelStride 1 (planar chroma) work too', () {
      final out = toNv21(
        width: 2,
        height: 2,
        planes: [
          FramePlane(bytes: Uint8List.fromList([1, 2, 3, 4]), rowStride: 2),
          FramePlane(bytes: Uint8List.fromList([50]), rowStride: 1),
          FramePlane(bytes: Uint8List.fromList([60]), rowStride: 1),
        ],
      );
      expect(out, [1, 2, 3, 4, 60, 50]);
    });

    test('one packed NV21 plane (what camera_android_camerax delivers) is passed through unchanged', () {
      final nv21 = Uint8List.fromList(List.generate(4 * 2 * 3 ~/ 2, (i) => i));
      final out = toNv21(width: 4, height: 2, planes: [FramePlane(bytes: nv21, rowStride: 4)]);
      expect(identical(out, nv21), isTrue);
    });

    test('one NV21 plane with padded rows is repacked', () {
      const w = 4;
      const h = 2;
      const stride = 6;
      // Y rows then one VU row, each 6 bytes apart; padding = 0xEE.
      final p = Uint8List.fromList([
        0, 1, 2, 3, 0xEE, 0xEE, //
        10, 11, 12, 13, 0xEE, 0xEE,
        90, 80, 91, 81, 0xEE, 0xEE,
      ]);
      final out = toNv21(
        width: w,
        height: h,
        planes: [FramePlane(bytes: p, rowStride: stride)],
      );
      expect(out, [0, 1, 2, 3, 10, 11, 12, 13, 90, 80, 91, 81]);
    });

    test('odd sizes round the chroma up', () {
      final out = toNv21(
        width: 3,
        height: 3,
        planes: [
          FramePlane(bytes: Uint8List(9), rowStride: 3),
          FramePlane(bytes: Uint8List.fromList([1, 2, 3, 4]), rowStride: 2),
          FramePlane(bytes: Uint8List.fromList([5, 6, 7, 8]), rowStride: 2),
        ],
      );
      expect(out.length, 9 + 2 * 2 * 2);
      expect(out.sublist(9), [5, 1, 6, 2, 7, 3, 8, 4]);
    });

    test('planes too short for the size, or a stride below the width → FrameFormatError (no out-of-range read)', () {
      expect(() => toNv21(width: 4, height: 4, planes: [FramePlane(bytes: Uint8List(10), rowStride: 4)]), throwsA(isA<FrameFormatError>()));
      expect(() => toNv21(width: 4, height: 2, planes: [FramePlane(bytes: Uint8List(12), rowStride: 3)]), throwsA(isA<FrameFormatError>()));
      expect(
        () => toNv21(
          width: 4,
          height: 4,
          planes: [
            FramePlane(bytes: Uint8List(16), rowStride: 4),
            FramePlane(bytes: Uint8List(2), rowStride: 4, pixelStride: 2),
            FramePlane(bytes: Uint8List(8), rowStride: 4, pixelStride: 2),
          ],
        ),
        throwsA(isA<FrameFormatError>()),
      );
      expect(() => toNv21(width: 4, height: 4, planes: const []), throwsA(isA<FrameFormatError>()));
    });
  });
}
