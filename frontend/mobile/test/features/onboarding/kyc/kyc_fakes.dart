// Scripted replies are typed `Object` (a Problem or a domain exception) and
// are rethrown as given.
// ignore_for_file: only_throw_errors

import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/media/image_compressor.dart';
import 'package:citypulse_mobile/core/media/image_quality.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/data/face_analyzer.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/data/kyc_temp_store.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/blink_detector.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_repository.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_capture_controller.dart';
import 'package:material_ui/material_ui.dart';

/// Synthetic images only (never an ID card): generated in code.
abstract final class Fixtures {
  /// Mid-grey checkerboard: bright and sharp.
  static LumaImage sharp({int size = 160, int cell = 4, int lo = 70, int hi = 190}) {
    final px = Uint8List(size * size);
    for (var y = 0; y < size; y++) {
      for (var x = 0; x < size; x++) {
        px[y * size + x] = ((x ~/ cell) + (y ~/ cell)).isEven ? lo : hi;
      }
    }
    return LumaImage(size, size, px);
  }

  /// Same pattern, very dark.
  static LumaImage dark({int size = 160}) => sharp(size: size, lo: 5, hi: 30);

  /// Smooth horizontal gradient: bright enough, no edges (blurry).
  static LumaImage blurry({int size = 160}) {
    final px = Uint8List(size * size);
    for (var y = 0; y < size; y++) {
      for (var x = 0; x < size; x++) {
        px[y * size + x] = 100 + (x * 60 ~/ size);
      }
    }
    return LumaImage(size, size, px);
  }

  /// A valid 1 × 1 PNG (what the fake compressor "outputs", so thumbnails decode).
  static final Uint8List png = base64Decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==',
  );

  /// A minimal JPEG byte stream: SOI, optional APP1 Exif, APP0 JFIF, SOS, EOI.
  static Uint8List jpeg({bool exif = false}) => Uint8List.fromList([
    0xFF, 0xD8, //
    if (exif) ...[0xFF, 0xE1, 0x00, 0x0E, 0x45, 0x78, 0x69, 0x66, 0x00, 0x00, 0, 0, 0, 0, 0, 0],
    0xFF, 0xE0, 0x00, 0x10, 0x4A, 0x46, 0x49, 0x46, 0x00, 1, 1, 0, 0, 1, 0, 1, 0, 0,
    0xFF, 0xDA, 0x00, 0x02, 0x11, 0x22,
    0xFF, 0xD9,
  ]);
}

/// Scriptable [KycRepository].
class FakeKycRepository implements KycRepository {
  final List<Object> uploadUrlReplies = [];
  final List<Object?> submitReplies = [];
  final List<Object> statusReplies = [];
  int uploadUrlCalls = 0;
  final List<String> submittedIds = [];
  final List<BlinkLiveness> submittedLiveness = [];
  int statusCalls = 0;

  static KycUploadSession session(String id) => KycUploadSession(
    kycRecordId: id,
    uploads: {
      for (final d in KycDocument.values)
        d: KycUploadTarget(
          url: 'http://storage.test/kyc-private/user/$id/${d.wire}.jpg?X-Amz-Signature=sig',
          key: 'user/$id/${d.wire}.jpg',
          method: 'PUT',
          headers: const {'Content-Type': 'image/jpeg'},
          expiresAt: null,
        ),
    },
  );

  @override
  Future<KycUploadSession> requestUploadUrls() async {
    uploadUrlCalls++;
    final reply = uploadUrlReplies.isEmpty ? session('rec-$uploadUrlCalls') : uploadUrlReplies.removeAt(0);
    if (reply is KycUploadSession) return reply;
    throw reply;
  }

  @override
  Future<void> submit(String kycRecordId, BlinkLiveness liveness) async {
    submittedIds.add(kycRecordId);
    submittedLiveness.add(liveness);
    final reply = submitReplies.isEmpty ? null : submitReplies.removeAt(0);
    if (reply != null) throw reply;
  }

  @override
  Future<KycStatusResult> status() async {
    statusCalls++;
    final reply = statusReplies.isEmpty ? const KycStatusResult(status: KycStatus.pending) : statusReplies.removeAt(0);
    if (reply is KycStatusResult) return reply;
    throw reply;
  }
}

/// Records uploads; throws scripted errors per call.
class FakeKycUploader implements KycFileUploader {
  final List<Object?> replies = [];
  final List<(String url, int bytes)> uploads = [];

  @override
  Future<void> upload(KycUploadTarget target, Uint8List bytes, {void Function(double fraction)? onProgress}) async {
    final reply = replies.isEmpty ? null : replies.removeAt(0);
    if (reply != null) throw reply;
    onProgress?.call(0.5);
    uploads.add((target.url, bytes.length));
  }
}

/// A camera without a device: [emit] pushes frames, [takePicture] returns a
/// cache path (read back through [MemoryKycTempStore]).
class FakeCaptureCamera implements CaptureCamera {
  new(this.facing, {List<String>? events}) : events = events ?? [];

  @override
  final CameraFacing facing;
  FutureOr<void> Function(CameraFrame frame)? _onFrame;
  void Function()? _onRawFrame;
  bool initialized = false;
  bool disposed = false;
  int disposeCalls = 0;
  int pictures = 0;
  Object? initError;

  /// Shared log of open/close steps across cameras ("init back", "disposed back" …).
  final List<String> events;

  /// When set, `dispose()` waits for it (a slow platform release).
  Completer<void>? disposeGate;

  bool get streaming => _onFrame != null;

  @override
  Future<void> initialize() async {
    events.add('init ${facing.name}');
    if (initError != null) throw initError!;
    initialized = true;
  }

  @override
  Widget buildPreview() => const ColoredBox(key: Key('fake-preview'), color: Colors.black);

  @override
  Future<void> startFrames(
    FutureOr<void> Function(CameraFrame frame) onFrame, {
    Duration minInterval = Duration.zero,
    void Function()? onRawFrame,
  }) async {
    if (disposed) throw const CameraUnavailable();
    _onFrame = onFrame;
    _onRawFrame = onRawFrame;
  }

  @override
  Future<void> stopFrames() async {
    _onFrame = null;
    _onRawFrame = null;
  }

  /// A preview frame that arrives but is not analysed (keeps the watchdog quiet).
  void tick() => _onRawFrame?.call();

  Future<void> emit(LumaImage luma, DateTime at) async {
    _onRawFrame?.call();
    await _onFrame?.call(
      CameraFrame(
        width: luma.width,
        height: luma.height,
        bytesPerRow: luma.width,
        bytes: luma.pixels,
        luma: luma,
        rotationDegrees: 0,
        at: at,
      ),
    );
  }

  @override
  Future<String> takePicture() async {
    if (disposed) throw const CameraUnavailable();
    await stopFrames();
    pictures++;
    return 'cache/CAP$pictures.jpg';
  }

  @override
  Future<void> dispose() async {
    disposeCalls++;
    if (disposed) return;
    disposed = true;
    _onFrame = null;
    _onRawFrame = null;
    await disposeGate?.future;
    events.add('disposed ${facing.name}');
  }
}

/// Scripted face results for the selfie screen.
class FakeFaceAnalyzer implements FaceAnalyzer {
  List<FaceSample> next = const [FaceSample(leftEyeOpen: 0.9, rightEyeOpen: 0.9)];

  /// When set, every analysis throws it (like ML Kit rejecting a frame).
  Object? error;
  int analyses = 0;
  bool closed = false;

  @override
  Future<List<FaceSample>> analyze(CameraFrame frame) async {
    analyses++;
    if (closed) throw StateError('analyzer used after close');
    if (error != null) throw error!;
    return next;
  }

  @override
  Future<void> close() async => closed = true;
}

/// Still decoder that reports a fixed size and sample (no engine codec).
StillDecoder fakeStillDecoder({int width = 1920, int height = 1080, LumaImage? sample}) =>
    (bytes) async => DecodedStill(width: width, height: height, sample: sample ?? Fixtures.sharp());

/// Compressor whose plugin call returns a small JPEG without EXIF.
ImageCompressor fakeCompressor() => ImageCompressor(
  compress: (
    path, {
    required minWidth,
    required minHeight,
    required quality,
    required format,
    required keepExif,
    required autoCorrectionAngle,
  }) async => Fixtures.png,
);

/// [KycTempStore] without disk IO (widget tests run in fake async).
class MemoryKycTempStore extends KycTempStore {
  new() : super(Directory('memory-kyc'));

  final List<String> adopted = [];
  final List<String> deleted = [];
  int clears = 0;

  @override
  Future<String> adopt(String cameraPath) async {
    adopted.add(cameraPath);
    return 'kyc/${adopted.length}.jpg';
  }

  @override
  Future<Uint8List> read(String path) async => Fixtures.jpeg();

  @override
  Future<void> delete(String path) async => deleted.add(path);

  @override
  Future<void> clear() async => clears++;
}
