import 'dart:typed_data';

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';

/// Problem codes of the crew endpoints (SAD Tables 4.10–4.11, §20.3).
abstract final class CrewProblemCodes {
  static const notAssignedCrew = 'NOT_ASSIGNED_CREW';
  static const ticketInvalidTransition = 'TICKET_INVALID_TRANSITION';
  static const outsideGeofence = 'OUTSIDE_GEOFENCE';
  static const photoTooOld = 'PHOTO_TOO_OLD';
  static const mediaKeyNotOwned = 'MEDIA_KEY_NOT_OWNED';
  static const ticketNotFound = 'TICKET_NOT_FOUND';
}

/// The crew endpoints (SAD Table 4.4 Workflow + Media rows). Every failure is
/// a `Problem` (core/network).
abstract interface class WorkOrdersRepository {
  /// `GET /api/civic/work-orders/mine[?lat&lng]` — both or neither.
  Future<List<WorkOrder>> mine({double? lat, double? lng});

  /// `POST /api/civic/work-orders/{id}/status` → `WorkOrderOut`.
  Future<WorkOrder> changeStatus(String workOrderId, WorkOrderStatusAction action);

  /// `POST /api/civic/work-orders/{id}/completion` → `WorkOrderOut`.
  Future<WorkOrder> complete(String workOrderId, CompletionProof proof);

  /// `GET /api/civic/tickets/{id}` (WORKER scope).
  Future<CrewTicket> ticket(String ticketId);

  /// `POST /api/civic/media/upload-urls {media_type: COMPLETION, count: 1, ticket_id}`.
  Future<UploadSlot> completionUploadUrl(String ticketId);
}

/// Storage said 403: the presigned URL expired. Ask for a new one.
class UploadExpired implements Exception {
  const new();

  @override
  String toString() => 'UploadExpired';
}

/// Any other upload failure after the uploader's own retries.
class UploadFailed implements Exception {
  const new({this.statusCode});

  final int? statusCode;

  @override
  String toString() => 'UploadFailed(${statusCode ?? 'network'})';
}

/// Direct `PUT` to storage (no auth header).
abstract interface class CompletionUploader {
  Future<void> upload(UploadSlot slot, Uint8List bytes, {void Function(double fraction)? onProgress});
}

/// GPS for the crew screens. Mocked fixes are **delivered** (with
/// `isMocked: true`) so the screens decide (R-11), never thrown.
abstract interface class CrewPositionPort {
  /// Asks for location permission when needed; `true` when granted.
  Future<bool> ensureAccess();

  /// One fix (throws when none is possible).
  Future<GeoPoint> currentFix();

  /// Foreground fixes while listened to.
  Stream<GeoPoint> fixes();
}
