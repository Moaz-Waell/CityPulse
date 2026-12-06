import 'dart:typed_data';

import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';

/// Identity `/kyc/*` calls (SAD Table 4.3). Every failure is the server's
/// `Problem` (core/network/problem.dart).
abstract interface class KycRepository {
  /// `POST /api/identity/kyc/upload-urls` `{}`.
  Future<KycUploadSession> requestUploadUrls();

  /// `POST /api/identity/kyc` → 202 `PENDING`.
  Future<void> submit(String kycRecordId, BlinkLiveness liveness);

  /// `GET /api/identity/kyc/status`.
  Future<KycStatusResult> status();
}

/// The presigned URL has expired (storage answered 403): ask for new URLs.
class KycUploadExpired implements Exception {
  const new();

  @override
  String toString() => 'KycUploadExpired';
}

/// Storage rejected or never received the file after the retries.
class KycUploadFailed implements Exception {
  const new({this.statusCode});

  /// `null` when the network failed.
  final int? statusCode;

  @override
  String toString() => 'KycUploadFailed(${statusCode ?? 'network'})';
}

/// Direct-to-storage upload (ADR-005). Throws [KycUploadExpired] or [KycUploadFailed].
abstract interface class KycFileUploader {
  Future<void> upload(KycUploadTarget target, Uint8List bytes, {void Function(double fraction)? onProgress});
}
