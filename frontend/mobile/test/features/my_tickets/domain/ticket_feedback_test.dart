import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';
import 'package:flutter_test/flutter_test.dart';

TicketDetail detail({String status = 'RESOLVED', TicketSource? source = TicketSource.reporter, List<TicketPhoto> photos = const []}) =>
    TicketDetail(
      summary: TicketSummary(
        id: '7b1cdeaf-0000-4000-8000-0000000000a1',
        categoryId: 1,
        status: status,
        location: const ReportLocation(lat: 30.0444, lng: 31.2357),
        upvoteCount: 0,
        createdAt: DateTime.utc(2026, 12),
        updatedAt: DateTime.utc(2026, 12),
        source: source,
      ),
      photos: photos,
    );

TicketPhoto photo(String id, String type, DateTime created, {DateTime? captured}) =>
    TicketPhoto(id: id, mediaType: type, url: 'u/$id', createdAt: created, capturedAt: captured);

void main() {
  group('canAct (Table 1.3 rule 2)', () {
    test('only the reporter of a RESOLVED ticket may confirm or dispute', () {
      expect(canAct(detail()), isTrue);
      expect(canAct(detail(source: TicketSource.upvote)), isFalse);
      expect(canAct(detail(source: null)), isFalse);
    });

    test('no other status allows it', () {
      for (final s in TicketStatuses.all.where((s) => s != TicketStatuses.resolved)) {
        expect(canAct(detail(status: s)), isFalse, reason: s);
      }
      expect(TicketStatuses.all, hasLength(12));
    });

    test('an upvoter is a follower', () {
      expect(isFollower(detail(source: TicketSource.upvote)), isTrue);
      expect(isFollower(detail()), isFalse);
    });
  });

  group('rating', () {
    test('both ratings 1–5 are required', () {
      expect(const RatingDraft().isComplete, isFalse);
      expect(const RatingDraft(speed: 3).isComplete, isFalse);
      expect(const RatingDraft(speed: 3, quality: 5).isComplete, isTrue);
      expect(isValidStars(0), isFalse);
      expect(isValidStars(6), isFalse);
      expect(isValidStars(1), isTrue);
      expect(isValidStars(5), isTrue);
    });

    test('comment: trimmed, empty → null, ≤ 500', () {
      expect(const RatingDraft(speed: 1, quality: 1, comment: '   ').toRequest()!.comment, isNull);
      expect(const RatingDraft(speed: 1, quality: 1, comment: ' ok ').toRequest()!.comment, 'ok');
      final long = 'x' * 501;
      expect(RatingDraft(speed: 1, quality: 1, comment: long).commentTooLong, isTrue);
      expect(RatingDraft(speed: 1, quality: 1, comment: long).toRequest(), isNull);
      expect(RatingDraft(speed: 1, quality: 1, comment: 'x' * 500).toRequest(), isNotNull);
    });

    test('request body uses the API field names', () {
      expect(ConfirmationRequest(speedRating: 5, qualityRating: 4).toJson(), {'speed_rating': 5, 'quality_rating': 4});
      expect(ConfirmationRequest(speedRating: 5, qualityRating: 4, comment: 'fine').toJson(), {
        'speed_rating': 5,
        'quality_rating': 4,
        'comment': 'fine',
      });
      expect(() => ConfirmationRequest(speedRating: 0, qualityRating: 4), throwsArgumentError);
    });
  });

  group('dispute reason', () {
    test('1–500 characters after trim', () {
      expect(validDisputeReason('  '), isNull);
      expect(validDisputeReason(' The hole is back '), 'The hole is back');
      expect(validDisputeReason('x' * 500), hasLength(500));
      expect(validDisputeReason('x' * 501), isNull);
    });

    test('request body: reason + media_key (no location)', () {
      expect(const DisputeRequest(reason: 'back', mediaKey: 'uploads/a/b.jpg').toJson(), {
        'reason': 'back',
        'media_key': 'uploads/a/b.jpg',
      });
    });
  });

  group('before / after', () {
    test('before = earliest INITIAL, after = newest COMPLETION', () {
      final pair = beforeAfter([
        photo('i2', 'INITIAL', DateTime.utc(2026, 12, 2)),
        photo('c1', 'COMPLETION', DateTime.utc(2026, 12, 3)),
        photo('i1', 'INITIAL', DateTime.utc(2026, 12)),
        photo('c2', 'COMPLETION', DateTime.utc(2026, 12, 4)),
        photo('d1', 'DISPUTE', DateTime.utc(2026, 12, 5)),
      ]);
      expect(pair!.before!.id, 'i1');
      expect(pair.after.id, 'c2');
    });

    test('no COMPLETION photo → nothing to compare', () {
      expect(beforeAfter([photo('i1', 'INITIAL', DateTime.utc(2026, 12))]), isNull);
    });

    test('COMPLETION without INITIAL → before is missing', () {
      final pair = beforeAfter([photo('c1', 'COMPLETION', DateTime.utc(2026, 12, 3))]);
      expect(pair!.before, isNull);
      expect(pair.after.id, 'c1');
    });

    test('caption time = captured_at, else created_at', () {
      final p = photo('c', 'COMPLETION', DateTime.utc(2026, 12, 3), captured: DateTime.utc(2026, 12, 2, 9));
      expect(photoTime(p), DateTime.utc(2026, 12, 2, 9));
      expect(photoTime(photo('i', 'INITIAL', DateTime.utc(2026, 12))), DateTime.utc(2026, 12));
    });
  });
}
