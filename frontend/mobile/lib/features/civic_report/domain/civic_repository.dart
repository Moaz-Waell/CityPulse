import 'dart:typed_data';

import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';

/// The civic intake endpoints the report flow calls (SAD Table 4.4, Intake +
/// Media rows). Failures are thrown as `Problem`s.
abstract interface class CivicIntakeRepository {
  /// `GET /api/civic/categories` (active, by sort order).
  Future<List<CivicCategory>> categories();

  /// `POST /api/civic/media/upload-urls {media_type: "INITIAL", count}`.
  Future<List<MediaUploadTarget>> initialUploadUrls(int count);

  /// `GET /api/civic/tickets/nearby`: `null` when nothing open is within 30 m.
  Future<NearbyMatch?> nearby(ReportLocation location, int categoryId);

  /// `POST /api/civic/tickets` with header `Idempotency-Key` → `202` receipt.
  Future<IntakeReceipt> submit(Map<String, Object?> body, {required String idempotencyKey});

  /// `GET /api/civic/receipts/{id}`.
  Future<IntakeReceipt> receipt(String receiptId);
}

/// Storage answered 403: the presigned URL expired. Ask for new URLs.
class MediaUploadExpired implements Exception {
  const new();

  @override
  String toString() => 'MediaUploadExpired';
}

/// Any other upload failure after the uploader's own retries.
class MediaUploadFailed implements Exception {
  const new({this.statusCode});

  final int? statusCode;

  @override
  String toString() => 'MediaUploadFailed(${statusCode ?? 'network'})';
}

/// Direct-to-storage `PUT` (ADR-005). Throws [MediaUploadExpired] or [MediaUploadFailed].
abstract interface class MediaUploader {
  Future<void> upload(MediaUploadTarget target, Uint8List bytes, {void Function(double fraction)? onProgress});
}
