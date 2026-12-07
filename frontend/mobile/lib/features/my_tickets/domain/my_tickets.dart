import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:meta/meta.dart';

/// How the citizen is linked to a ticket (`ticket_subscribers`, architecture.md §17).
enum TicketSource {
  reporter('REPORTER'),
  upvote('UPVOTE');

  new(this.wire);

  final String wire;

  static TicketSource? fromWire(Object? value) {
    for (final s in values) {
      if (s.wire == value) return s;
    }
    return null;
  }
}

/// `GET /api/civic/tickets/mine` item.
@immutable
class TicketSummary {
  const new({
    required this.id,
    required this.categoryId,
    required this.status,
    required this.location,
    required this.upvoteCount,
    required this.createdAt,
    required this.updatedAt,
    this.landmarkText,
    this.source,
  });

  final String id;
  final int categoryId;

  /// Ticket state wire value (SAD Table 1.3), e.g. `SUBMITTED`.
  final String status;
  final ReportLocation location;
  final String? landmarkText;
  final int upvoteCount;
  final TicketSource? source;
  final DateTime createdAt;
  final DateTime updatedAt;

  String get ref => ticketRef(id);

  @override
  bool operator ==(Object other) => other is TicketSummary && other.id == id && other.status == status && other.updatedAt == updatedAt;

  @override
  int get hashCode => Object.hash(id, status, updatedAt);

  @override
  String toString() => 'TicketSummary($ref, $status)';
}

/// One page of `/tickets/mine`; [nextCursor] is opaque, `null` on the last page.
@immutable
class TicketPage {
  const new({required this.items, this.nextCursor});

  final List<TicketSummary> items;
  final String? nextCursor;
}

/// `history[]` entry of `GET /tickets/{id}`.
@immutable
class TicketHistoryEntry {
  const new({required this.toStatus, required this.changedAt, this.fromStatus, this.actorRole, this.reason});

  final String? fromStatus;
  final String toStatus;
  final String? actorRole;
  final String? reason;
  final DateTime changedAt;
}

/// `photos[]` entry of `GET /tickets/{id}`; [url] is a presigned `GET` (15 min).
@immutable
class TicketPhoto {
  const new({required this.id, required this.mediaType, required this.url, this.expiresAt, this.capturedAt, this.createdAt});

  final String id;
  final String mediaType;
  final String url;
  final DateTime? expiresAt;
  final DateTime? capturedAt;
  final DateTime? createdAt;

  @override
  String toString() => 'TicketPhoto($mediaType, <redacted>)';
}

/// `GET /api/civic/tickets/{id}`.
@immutable
class TicketDetail {
  const new({
    required this.summary,
    this.severity,
    this.zoneId,
    this.resolvedAt,
    this.closedAt,
    this.history = const [],
    this.photos = const [],
  });

  final TicketSummary summary;
  final String? severity;
  final int? zoneId;
  final DateTime? resolvedAt;
  final DateTime? closedAt;
  final List<TicketHistoryEntry> history;
  final List<TicketPhoto> photos;

  String get id => summary.id;
}

/// The ticket read endpoints for citizens (SAD Table 4.4).
abstract interface class TicketsRepository {
  /// `GET /api/civic/tickets/mine?limit&cursor`.
  Future<TicketPage> mine({String? cursor, int limit = 20});

  /// `GET /api/civic/tickets/{id}`; `404 TICKET_NOT_FOUND` as a `Problem`.
  Future<TicketDetail> detail(String ticketId);
}
