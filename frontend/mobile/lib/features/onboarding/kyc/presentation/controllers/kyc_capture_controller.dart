import 'dart:typed_data';

import 'package:citypulse_mobile/core/media/image_compressor.dart';
import 'package:citypulse_mobile/core/media/image_quality.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/data/kyc_temp_store.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'kyc_capture_controller.g.dart';

/// The compressed photos of the attempt in progress (memory only) and when
/// the selfie's blink happened.
@immutable
class KycCaptureState {
  const new({this.images = const {}, this.blinkCompletedAt});

  final Map<KycDocument, Uint8List> images;
  final DateTime? blinkCompletedAt;

  bool has(KycDocument d) => images.containsKey(d);

  bool get complete => KycDocument.values.every(has) && blinkCompletedAt != null;

  @override
  String toString() => 'KycCaptureState(${images.keys.map((d) => d.wire).join(',')})';
}

/// Decodes a still for the R3 check (injectable: the engine codec).
typedef StillDecoder = Future<DecodedStill> Function(Uint8List bytes);

@riverpod
StillDecoder kycStillDecoder(Ref ref) => decodeStill;

/// Still thresholds: ID photos need sharp text; a face is naturally smoother.
const idStillThresholds = QualityThresholds();
const selfieStillThresholds = QualityThresholds(minSharpness: 12);

/// Holds the attempt's photos across the capture → review screens (P2-05 R3).
@Riverpod(keepAlive: true)
class KycCaptureController extends _$KycCaptureController {
  @override
  KycCaptureState build() => const KycCaptureState();

  /// Moves the camera file into the KYC temp folder, checks it (size, light,
  /// blur), compresses it and keeps the bytes; the file is deleted either way.
  /// Returns the issue when the photo must be retaken, `null` when kept.
  Future<QualityIssue?> accept(KycDocument document, String cameraPath, {DateTime? blinkCompletedAt}) async {
    final store = ref.read(kycTempStoreProvider);
    final path = await store.adopt(cameraPath);
    try {
      final still = await ref.read(kycStillDecoderProvider)(await store.read(path));
      final issue = checkStill(
        width: still.width,
        height: still.height,
        sample: still.sample,
        t: document == KycDocument.selfie ? selfieStillThresholds : idStillThresholds,
      );
      if (issue != null) return issue;
      final bytes = await ref.read(imageCompressorProvider).compressFile(path, width: still.width, height: still.height);
      if (!ref.mounted) return null;
      state = KycCaptureState(
        images: {...state.images, document: bytes},
        blinkCompletedAt: document == KycDocument.selfie ? blinkCompletedAt : state.blinkCompletedAt,
      );
      return null;
    } finally {
      await store.delete(path);
    }
  }

  void retake(KycDocument document) {
    final images = {...state.images}..remove(document);
    state = KycCaptureState(images: images, blinkCompletedAt: document == KycDocument.selfie ? null : state.blinkCompletedAt);
  }

  /// Forgets every photo and deletes the temp folder (submit done, cancel, intro).
  Future<void> clear() async {
    state = const KycCaptureState();
    await ref.read(kycTempStoreProvider).clear();
  }

  Future<Uint8List> read(KycDocument document) async {
    final bytes = state.images[document];
    if (bytes == null) throw StateError('photo missing: ${document.wire}');
    return bytes;
  }
}
