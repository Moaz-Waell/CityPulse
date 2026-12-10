import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:meta/meta.dart';

/// A ticket location `{"lat", "lng"}` (SAD Table 4.1). [toString] hides it.
@immutable
class WorkSite {
  const new({required this.lat, required this.lng});

  final double lat;
  final double lng;

  @override
  bool operator ==(Object other) => other is WorkSite && other.lat == lat && other.lng == lng;

  @override
  int get hashCode => Object.hash(lat, lng);

  @override
  String toString() => 'WorkSite(<redacted>)';
}

/// `WorkOrderOut` (`POST …/status`, `…/completion`) and `WorkOrderItem`
/// (`GET /work-orders/mine`, architecture.md §20.3). The item-only fields
/// ([categoryId], [severity], [location], [landmarkText], [distanceM]) are
/// `null` on a `WorkOrderOut`; [severity] is also `null` for an untriaged
/// ticket and [distanceM] when `mine` was called without a position.
@immutable
class WorkOrder {
  const new({
    required this.id,
    required this.ticketId,
    required this.crewId,
    required this.status,
    required this.ticketStatus,
    required this.assignedAt,
    this.completedAt,
    this.categoryId,
    this.severity,
    this.location,
    this.landmarkText,
    this.distanceM,
  });

  final String id;
  final String ticketId;
  final int crewId;

  /// Work-order status: `ACTIVE`, `COMPLETED`, `CANCELLED`.
  final String status;

  /// Ticket status wire value (SAD Table 1.3).
  final String ticketStatus;
  final DateTime assignedAt;
  final DateTime? completedAt;
  final int? categoryId;
  final String? severity;
  final WorkSite? location;
  final String? landmarkText;
  final double? distanceM;

  String get ticketRef => ticketRefFor(ticketId);

  /// Keeps this item's fields and takes the status fields of [out]
  /// (a `WorkOrderOut` has no location, category or distance).
  WorkOrder mergeOut(WorkOrder out) => WorkOrder(
    id: id,
    ticketId: ticketId,
    crewId: out.crewId,
    status: out.status,
    ticketStatus: out.ticketStatus,
    assignedAt: out.assignedAt,
    completedAt: out.completedAt,
    categoryId: categoryId,
    severity: severity,
    location: location,
    landmarkText: landmarkText,
    distanceM: distanceM,
  );

  @override
  bool operator ==(Object other) =>
      other is WorkOrder && other.id == id && other.status == status && other.ticketStatus == ticketStatus && other.distanceM == distanceM;

  @override
  int get hashCode => Object.hash(id, status, ticketStatus, distanceM);

  @override
  String toString() => 'WorkOrder($ticketRef, $status/$ticketStatus)';
}

/// `"CP-"` + the first 8 hex digits of the ticket id, upper case (§17).
String ticketRefFor(String ticketId) {
  final hex = ticketId.replaceAll('-', '');
  return 'CP-${(hex.length >= 8 ? hex.substring(0, 8) : hex).toUpperCase()}';
}

/// `POST /work-orders/{id}/status {action}` (§20.3).
enum WorkOrderStatusAction {
  startTravel('START_TRAVEL', 'ASSIGNED', 'EN_ROUTE'),
  startWork('START_WORK', 'EN_ROUTE', 'IN_PROGRESS');

  new(this.wire, this.fromStatus, this.toStatus);

  final String wire;
  final String fromStatus;
  final String toStatus;
}

/// `photos[]` item of `GET /tickets/{id}`; [url] is a presigned `GET`.
@immutable
class CrewPhoto {
  const new({required this.id, required this.mediaType, required this.url});

  final String id;

  /// `INITIAL`, `COMPLETION` or `DISPUTE`.
  final String mediaType;
  final String url;

  @override
  String toString() => 'CrewPhoto($mediaType, <redacted>)';
}

/// `history[]` item of `GET /tickets/{id}`.
@immutable
class CrewHistoryEntry {
  const new({required this.toStatus, required this.changedAt, this.fromStatus, this.actorRole});

  final String? fromStatus;
  final String toStatus;
  final String? actorRole;
  final DateTime changedAt;
}

/// `work_order` of `GET /tickets/{id}` (P5-01 B): optional in the schema,
/// always sent; `null` when the ticket has none.
@immutable
class TicketWorkOrderRef {
  const new({required this.id, required this.crewId, required this.status});

  final String id;
  final int crewId;
  final String status;
}

/// The parts of `GET /tickets/{id}` the crew app shows (WORKER scope, §17).
@immutable
class CrewTicket {
  const new({
    required this.id,
    required this.status,
    required this.categoryId,
    required this.location,
    this.landmarkText,
    this.photos = const [],
    this.history = const [],
    this.workOrder,
  });

  final String id;
  final String status;
  final int categoryId;
  final WorkSite location;
  final String? landmarkText;
  final List<CrewPhoto> photos;
  final List<CrewHistoryEntry> history;
  final TicketWorkOrderRef? workOrder;

  List<CrewPhoto> get initialPhotos => [
    for (final p in photos)
      if (p.mediaType == 'INITIAL') p,
  ];
}

/// One presigned `PUT` from `POST /media/upload-urls`. [toString] hides it.
@immutable
class UploadSlot {
  const new({required this.key, required this.url, required this.headers, this.method = 'PUT'});

  final String key;
  final String url;
  final String method;
  final Map<String, String> headers;

  @override
  String toString() => 'UploadSlot(<redacted>)';
}

/// Body of `POST /work-orders/{id}/completion` (§20.3): the shutter-time fix
/// and the shutter time, UTC with `Z`.
@immutable
class CompletionProof {
  const new({required this.mediaKey, required this.fix, required this.capturedAt});

  final String mediaKey;
  final GeoPoint fix;
  final DateTime capturedAt;

  Map<String, Object?> toJson() => {
    'media_key': mediaKey,
    'capture_location': {'lat': fix.lat, 'lng': fix.lng, 'accuracy_m': fix.accuracyM},
    'captured_at': capturedAt.toUtc().toIso8601String(),
  };

  @override
  String toString() => 'CompletionProof(<redacted>)';
}
