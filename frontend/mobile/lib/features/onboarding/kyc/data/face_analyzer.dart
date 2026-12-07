import 'dart:ui' show Size;

import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/blink_detector.dart';
import 'package:google_mlkit_face_detection/google_mlkit_face_detection.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'face_analyzer.g.dart';

/// Faces + eye-open probabilities of one frame (R5).
abstract interface class FaceAnalyzer {
  Future<List<FaceSample>> analyze(CameraFrame frame);
  Future<void> close();
}

/// ML Kit face detection, classification on, on the front-camera stream.
class MlKitFaceAnalyzer implements FaceAnalyzer {
  final _detector = FaceDetector(options: FaceDetectorOptions(enableClassification: true, minFaceSize: 0.15));

  @override
  Future<List<FaceSample>> analyze(CameraFrame frame) async {
    final image = InputImage.fromBytes(
      bytes: frame.bytes,
      metadata: InputImageMetadata(
        size: Size(frame.width.toDouble(), frame.height.toDouble()),
        rotation: InputImageRotationValue.fromRawValue(frame.rotationDegrees) ?? InputImageRotation.rotation0deg,
        format: frame.nv21 ? InputImageFormat.nv21 : InputImageFormat.bgra8888,
        bytesPerRow: frame.bytesPerRow,
      ),
    );
    final faces = await _detector.processImage(image);
    return [for (final f in faces) FaceSample(leftEyeOpen: f.leftEyeOpenProbability, rightEyeOpen: f.rightEyeOpenProbability)];
  }

  @override
  Future<void> close() => _detector.close();
}

@riverpod
FaceAnalyzer faceAnalyzer(Ref ref) {
  final analyzer = MlKitFaceAnalyzer();
  ref.onDispose(analyzer.close);
  return analyzer;
}
