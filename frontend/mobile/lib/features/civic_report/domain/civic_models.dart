import 'dart:typed_data';

import 'package:meta/meta.dart';

/// Problem codes of the civic intake endpoints (SAD Tables 4.10–4.11,
/// architecture.md §17). Shared codes live in `ProblemCodes`.
abstract final class CivicProblemCodes {
  static const intakeUnavailable = 'INTAKE_UNAVAILABLE';
  static const idempotencyKeyReused = 'IDEMPOTENCY_KEY_REUSED';
  static const mediaKeyNotOwned = 'MEDIA_KEY_NOT_OWNED';
  static const receiptNotFound = 'RECEIPT_NOT_FOUND';
  static const ticketNotFound = 'TICKET_NOT_FOUND';
}

/// Receipt `failure_code` values (SAD Table 4.11, architecture.md §17).
abstract final class ReceiptFailureCodes {
  static const mediaMissing = 'MEDIA_MISSING';
  static const categoryInactive = 'CATEGORY_INACTIVE';
  static const upvoteTargetClosed = 'UPVOTE_TARGET_CLOSED';
  static const intakeFailed = 'INTAKE_FAILED';
}

/// `GET /api/civic/categories` item.
@immutable
class CivicCategory {
  const new({required this.id, required this.code, required this.name, this.departmentId, this.slaHours});

  final int id;

  /// e.g. `ROADS_PAVEMENT`: the app shows its own text for known codes.
  final String code;

  /// English name from the server (fallback for unknown codes).
  final String name;
  final int? departmentId;
  final int? slaHours;

  @override
  bool operator ==(Object other) => other is CivicCategory && other.id == id && other.code == code && other.name == name;

  @override
  int get hashCode => Object.hash(id, code, name);

  @override
  String toString() => 'CivicCategory($id, $code)';
}

/// A position on the map, platform-free. [toString] hides the coordinates.
@immutable
class ReportLocation {
  const new({required this.lat, required this.lng});

  final double lat;
  final double lng;

  /// The box the API accepts (architecture.md §17, same as identity).
  static const minLat = 22.0;
  static const maxLat = 31.8;
  static const minLng = 24.6;
  static const maxLng = 37.0;

  bool get insideEgypt => lat >= minLat && lat <= maxLat && lng >= minLng && lng <= maxLng;

  /// `{"lat", "lng"}` (SAD Table 4.1).
  Map<String, double> toJson() => {'lat': lat, 'lng': lng};

  @override
  bool operator ==(Object other) => other is ReportLocation && other.lat == lat && other.lng == lng;

  @override
  int get hashCode => Object.hash(lat, lng);

  @override
  String toString() => 'ReportLocation(<redacted>)';
}

/// One presigned `PUT` from `POST /api/civic/media/upload-urls`. [toString]
/// hides the URL and the key.
@immutable
class MediaUploadTarget {
  const new({
    required this.key,
    required this.url,
    required this.headers,
    this.method = 'PUT',
    this.maxBytes = maxPhotoBytes,
    this.expiresAt,
  });

  final String key;
  final String url;
  final String method;
  final Map<String, String> headers;
  final int maxBytes;
  final DateTime? expiresAt;

  @override
  String toString() => 'MediaUploadTarget(<redacted>)';
}

/// Storage limit for one photo (`max_bytes`, architecture.md §17).
const int maxPhotoBytes = 1048576;

/// `GET /api/civic/tickets/nearby` match: an open ticket of the same
/// category within 30 m.
@immutable
class NearbyMatch {
  const new({required this.ticketId, required this.status, required this.distanceM, required this.upvoteCount, this.photoUrl});

  final String ticketId;

  /// Ticket state wire value, e.g. `SUBMITTED`.
  final String status;
  final double distanceM;
  final int upvoteCount;

  /// Presigned `GET` of the earliest photo (15 min), `null` if none.
  final String? photoUrl;

  @override
  bool operator ==(Object other) => other is NearbyMatch && other.ticketId == ticketId && other.status == status;

  @override
  int get hashCode => Object.hash(ticketId, status);

  @override
  String toString() => 'NearbyMatch($status, ${distanceM.toStringAsFixed(0)} m)';
}

/// Intake receipt states (Redis only, SAD Table 1.3 note, DESIGN_SYSTEM §3.1).
enum ReceiptStatus {
  queued('QUEUED'),
  accepted('ACCEPTED'),
  merged('MERGED'),
  failed('FAILED');

  new(this.wire);

  final String wire;

  bool get isFinal => this != queued;

  static ReceiptStatus? fromWire(Object? value) {
    for (final s in values) {
      if (s.wire == value) return s;
    }
    return null;
  }
}

/// `GET /api/civic/receipts/{id}` (and the `202` of `POST /tickets`).
@immutable
class IntakeReceipt {
  const new({required this.receiptId, required this.status, this.ticketId, this.failureCode});

  final String receiptId;
  final ReceiptStatus status;
  final String? ticketId;
  final String? failureCode;

  @override
  bool operator ==(Object other) =>
      other is IntakeReceipt &&
      other.receiptId == receiptId &&
      other.status == status &&
      other.ticketId == ticketId &&
      other.failureCode == failureCode;

  @override
  int get hashCode => Object.hash(receiptId, status, ticketId, failureCode);

  @override
  String toString() => 'IntakeReceipt(${status.wire}${failureCode == null ? '' : ' $failureCode'})';
}

/// One compressed photo of the draft, kept in memory only. [toString] has no bytes.
@immutable
class ReportPhoto {
  const new({required this.id, required this.bytes, this.fromGallery = false});

  /// Local id (for the tile list), not sent anywhere.
  final int id;
  final Uint8List bytes;
  final bool fromGallery;

  @override
  String toString() => 'ReportPhoto($id, ${bytes.length} B)';
}

/// `"CP-"` + the first 8 hex digits of the ticket id, upper case
/// (architecture.md §17: clients compute the same label as the worker).
String ticketRef(String ticketId) {
  final hex = ticketId.replaceAll('-', '');
  return 'CP-${(hex.length >= 8 ? hex.substring(0, 8) : hex).toUpperCase()}';
}
