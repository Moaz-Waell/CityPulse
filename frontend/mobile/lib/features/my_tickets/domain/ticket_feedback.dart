import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:meta/meta.dart';

/// Ticket state wire values (SAD Table 1.3).
abstract final class TicketStatuses {
  static const submitted = 'SUBMITTED';
  static const triaged = 'TRIAGED';
  static const assigned = 'ASSIGNED';
  static const enRoute = 'EN_ROUTE';
  static const inProgress = 'IN_PROGRESS';
  static const resolved = 'RESOLVED';
  static const closedVerified = 'CLOSED_VERIFIED';
  static const closedAuto = 'CLOSED_AUTO';
  static const closedByManager = 'CLOSED_BY_MANAGER';
  static const disputedEscalated = 'DISPUTED_ESCALATED';
  static const reopened = 'REOPENED';
  static const rejected = 'REJECTED';

  static const List<String> all = [
    submitted,
    triaged,
    assigned,
    enRoute,
    inProgress,
    resolved,
    closedVerified,
    closedAuto,
    closedByManager,
    disputedEscalated,
    reopened,
    rejected,
  ];
}

/// Problem codes of the Feedback + Media endpoints (architecture.md §20.4, §17).
abstract final class FeedbackProblemCodes {
  static const notTicketReporter = 'NOT_TICKET_REPORTER';
  static const ticketInvalidTransition = 'TICKET_INVALID_TRANSITION';
  static const disputeExists = 'DISPUTE_EXISTS';
  static const mediaKeyNotOwned = 'MEDIA_KEY_NOT_OWNED';
  static const ticketNotFound = 'TICKET_NOT_FOUND';
}

/// Photo `media_type` values (§17).
abstract final class TicketMediaTypes {
  static const initial = 'INITIAL';
  static const completion = 'COMPLETION';
  static const dispute = 'DISPUTE';
}

/// Longest comment / reason (§20.4).
const int maxFeedbackText = 500;

/// Only the reporter of a RESOLVED ticket confirms or disputes (Table 1.3 rule 2).
bool canAct(TicketDetail t) => t.summary.status == TicketStatuses.resolved && t.summary.source == TicketSource.reporter;

/// An upvoter: sees the status and gets updates, never the actions.
bool isFollower(TicketDetail t) => t.summary.source == TicketSource.upvote;

bool isValidStars(int? v) => v != null && v >= 1 && v <= 5;

/// Trimmed text, `null` when empty.
String? _trimmed(String? v) {
  final t = v?.trim() ?? '';
  return t.isEmpty ? null : t;
}

/// `POST /tickets/{id}/confirmation` body.
@immutable
class ConfirmationRequest {
  new({required this.speedRating, required this.qualityRating, this.comment}) {
    if (!isValidStars(speedRating) || !isValidStars(qualityRating)) throw ArgumentError('ratings must be 1–5');
    if (comment != null && comment!.length > maxFeedbackText) throw ArgumentError('comment too long');
  }

  final int speedRating;
  final int qualityRating;
  final String? comment;

  Map<String, Object?> toJson() => {'speed_rating': speedRating, 'quality_rating': qualityRating, 'comment': ?comment};
}

/// What the confirm sheet holds while the citizen picks stars.
@immutable
class RatingDraft {
  const new({this.speed, this.quality, this.comment = ''});

  final int? speed;
  final int? quality;
  final String comment;

  bool get commentTooLong => comment.trim().length > maxFeedbackText;

  bool get isComplete => isValidStars(speed) && isValidStars(quality);

  /// `null` until both ratings are set and the comment fits.
  ConfirmationRequest? toRequest() =>
      isComplete && !commentTooLong ? ConfirmationRequest(speedRating: speed!, qualityRating: quality!, comment: _trimmed(comment)) : null;
}

/// The trimmed reason, or `null` when it is empty or longer than 500.
String? validDisputeReason(String reason) {
  final t = _trimmed(reason);
  return t == null || t.length > maxFeedbackText ? null : t;
}

/// `POST /tickets/{id}/disputes` body (no location: the API takes none).
@immutable
class DisputeRequest {
  const new({required this.reason, required this.mediaKey});

  final String reason;
  final String mediaKey;

  Map<String, Object?> toJson() => {'reason': reason, 'media_key': mediaKey};
}

/// `DisputeOut` (architecture.md §20.4).
@immutable
class DisputeRecord {
  const new({
    required this.id,
    required this.ticketId,
    required this.status,
    required this.reason,
    required this.createdAt,
    this.workOrderId,
    this.decidedAt,
    this.decisionReason,
  });

  final String id;
  final String ticketId;
  final String? workOrderId;

  /// `OPEN` | `ACCEPTED` | `REJECTED`.
  final String status;
  final String reason;
  final DateTime createdAt;
  final DateTime? decidedAt;
  final String? decisionReason;

  @override
  String toString() => 'DisputeRecord($id, $status)';
}

/// The two photos `CpBeforeAfter` compares.
typedef BeforeAfterPair = ({TicketPhoto? before, TicketPhoto after});

DateTime _created(TicketPhoto p) => p.createdAt ?? p.capturedAt ?? DateTime.fromMillisecondsSinceEpoch(0, isUtc: true);

/// Earliest `INITIAL` vs newest `COMPLETION`; `null` without a `COMPLETION` photo.
BeforeAfterPair? beforeAfter(List<TicketPhoto> photos) {
  TicketPhoto? before;
  TicketPhoto? after;
  for (final p in photos) {
    if (p.mediaType == TicketMediaTypes.initial && (before == null || _created(p).isBefore(_created(before)))) before = p;
    if (p.mediaType == TicketMediaTypes.completion && (after == null || _created(p).isAfter(_created(after)))) after = p;
  }
  return after == null ? null : (before: before, after: after);
}

/// Caption time: when the photo was taken, else when it was stored.
DateTime? photoTime(TicketPhoto p) => p.capturedAt ?? p.createdAt;
