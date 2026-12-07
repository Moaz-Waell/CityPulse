import 'dart:typed_data';

import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:meta/meta.dart';

/// The three images of one e-KYC attempt, in capture order (SAD Table 4.3,
/// `POST /kyc/upload-urls` → `uploads.{id_front,id_back,selfie}`).
enum KycDocument {
  idFront('id_front'),
  idBack('id_back'),
  selfie('selfie');

  new(this.wire);

  final String wire;
}

/// `rejection_code` of `GET /kyc/status` (SAD Table 4.11). [unknown] covers a
/// code a newer server may send; the app then shows a generic message.
enum KycRejectionCode {
  uploadMissing('UPLOAD_MISSING'),
  livenessFailed('LIVENESS_FAILED'),
  idUnreadable('ID_UNREADABLE'),
  faceMismatch('FACE_MISMATCH'),
  duplicateIdentity('DUPLICATE_IDENTITY'),
  unknown('');

  new(this.wire);

  final String wire;

  static KycRejectionCode? fromWire(Object? value) {
    if (value is! String || value.isEmpty) return null;
    for (final c in values) {
      if (c.wire == value) return c;
    }
    return unknown;
  }

  /// `DUPLICATE_IDENTITY` cannot be fixed by the citizen ("Contact the municipality").
  bool get canRetry => this != duplicateIdentity;
}

/// Problem codes of the `/kyc/*` endpoints (SAD Table 4.10, P2-02 §3.2).
abstract final class KycProblemCodes {
  static const alreadyVerified = 'KYC_ALREADY_VERIFIED';
  static const inProgress = 'KYC_IN_PROGRESS';
  static const keyNotOwned = 'KYC_KEY_NOT_OWNED';

  /// `errors[].code` on 422 `VALIDATION_FAILED` for `kyc_record_id`.
  static const alreadyUsed = 'ALREADY_USED';
  static const recordIdField = 'kyc_record_id';
}

/// One presigned `PUT` target. The URL and key are secrets of a kind (they
/// grant a write and name the user): never log them, [toString] hides them.
@immutable
class KycUploadTarget {
  const new({required this.url, required this.key, required this.method, required this.headers, required this.expiresAt});

  final String url;
  final String key;
  final String method;

  /// Sent **exactly** (and nothing else that identifies the user).
  final Map<String, String> headers;
  final DateTime? expiresAt;

  @override
  String toString() => 'KycUploadTarget($method, <redacted>)';
}

/// `POST /kyc/upload-urls` → 200.
@immutable
class KycUploadSession {
  const new({required this.kycRecordId, required this.uploads});

  final String kycRecordId;
  final Map<KycDocument, KycUploadTarget> uploads;

  @override
  String toString() => 'KycUploadSession(${uploads.length} uploads)';
}

/// `GET /kyc/status` → 200.
@immutable
class KycStatusResult {
  const new({required this.status, this.rejectionCode, this.updatedAt});

  final KycStatus status;

  /// Only when [status] is `REJECTED`.
  final KycRejectionCode? rejectionCode;
  final DateTime? updatedAt;

  @override
  bool operator ==(Object other) => other is KycStatusResult && other.status == status && other.rejectionCode == rejectionCode;

  @override
  int get hashCode => Object.hash(status, rejectionCode);

  @override
  String toString() => 'KycStatusResult(${status.wire}${rejectionCode == null ? '' : ' ${rejectionCode!.wire}'})';
}

/// `liveness` of `POST /kyc` (architecture.md §15: challenge `BLINK`).
@immutable
class BlinkLiveness {
  const new(this.completedAt);

  static const challenge = 'BLINK';

  /// When the blink finished (UTC).
  final DateTime completedAt;

  Map<String, Object?> toJson() => {'challenge': challenge, 'completed_at': isoUtc(completedAt)};
}

/// UTC ISO 8601 with `Z`, whole seconds (CLAUDE.md §5).
String isoUtc(DateTime t) {
  final s = t.toUtc().toIso8601String();
  final dot = s.indexOf('.');
  return dot < 0 ? s : '${s.substring(0, dot)}Z';
}

/// Reads one captured (already compressed) image for upload.
typedef KycImageReader = Future<Uint8List> Function(KycDocument document);
