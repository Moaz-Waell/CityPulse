import 'dart:typed_data';

import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_repository.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/feedback_flows.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';
import 'package:flutter_test/flutter_test.dart';

import 'ticket_feedback_test.dart' show detail;

Problem problem(int status, String code, {Map<String, dynamic> extra = const {}, int? retryAfter}) =>
    Problem(code: code, title: code, status: status, extra: extra, retryAfter: retryAfter, retryable: status == 503);

const ticket = '7b1cdeaf-0000-4000-8000-0000000000a1';

/// Answers scripted per call; a [Problem] in the list is thrown.
class ScriptedRepo implements FeedbackRepository {
  final List<Object> confirmReplies = [];
  final List<Object> urlReplies = [];
  final List<Object> disputeReplies = [];
  final List<ConfirmationRequest> confirmed = [];
  final List<DisputeRequest> disputed = [];
  int urlCalls = 0;
  int _keys = 0;

  Object _next(List<Object> l, Object fallback) => l.isEmpty ? fallback : l.removeAt(0);

  @override
  Future<TicketDetail> confirm(String ticketId, ConfirmationRequest request) async {
    confirmed.add(request);
    final r = _next(confirmReplies, detail(status: 'CLOSED_VERIFIED'));
    if (r is Problem) throw r;
    return r as TicketDetail;
  }

  @override
  Future<MediaUploadTarget> disputeUploadUrl(String ticketId) async {
    urlCalls++;
    final r = _next(urlReplies, MediaUploadTarget(key: 'uploads/me/${++_keys}.jpg', url: 'u$_keys', headers: const {}));
    if (r is Problem) throw r;
    return r as MediaUploadTarget;
  }

  @override
  Future<DisputeRecord> dispute(String ticketId, DisputeRequest request) async {
    disputed.add(request);
    final r = _next(
      disputeReplies,
      DisputeRecord(id: 'd1', ticketId: ticketId, status: 'OPEN', reason: request.reason, createdAt: DateTime.utc(2026, 12, 10)),
    );
    if (r is Problem) throw r;
    return r as DisputeRecord;
  }
}

class ScriptedUploader implements MediaUploader {
  final List<Object?> replies = [];
  final List<String> urls = [];

  @override
  Future<void> upload(MediaUploadTarget target, Uint8List bytes, {void Function(double fraction)? onProgress}) async {
    urls.add(target.url);
    final r = replies.isEmpty ? null : replies.removeAt(0);
    if (r is Exception) throw r;
    onProgress?.call(1);
  }
}

void main() {
  late ScriptedRepo repo;
  late List<Duration> sleeps;
  Future<void> sleep(Duration d) async => sleeps.add(d);

  setUp(() {
    repo = ScriptedRepo();
    sleeps = [];
  });

  group('wait rule (§18)', () {
    test('max(back-off step, Retry-After), capped at 30 s', () {
      expect(waitBeforeRetry(0, problem(503, 'SERVICE_UNAVAILABLE')), const Duration(seconds: 2));
      expect(waitBeforeRetry(0, problem(503, 'SERVICE_UNAVAILABLE', retryAfter: 5)), const Duration(seconds: 5));
      expect(waitBeforeRetry(2, problem(503, 'SERVICE_UNAVAILABLE', retryAfter: 99)), const Duration(seconds: 30));
      expect(isWaitable(const Problem.network()), isTrue);
      expect(isWaitable(problem(422, 'VALIDATION_FAILED')), isFalse);
    });
  });

  group('ConfirmFlow', () {
    ConfirmFlow flow() =>
        ConfirmFlow(repo: repo, ticketId: ticket, request: ConfirmationRequest(speedRating: 5, qualityRating: 4), sleep: sleep);

    test('201 → done with the CLOSED_VERIFIED detail', () async {
      final out = await flow().run();
      expect((out as FeedbackDone).detail!.summary.status, 'CLOSED_VERIFIED');
      expect(repo.confirmed.single.toJson(), {'speed_rating': 5, 'quality_rating': 4});
    });

    test('503 waits Retry-After and resends the same body', () async {
      repo.confirmReplies.add(problem(503, 'SERVICE_UNAVAILABLE', retryAfter: 5));
      final waits = <Duration>[];
      final out = await flow().run(onProgress: (p) => p is FeedbackWaiting ? waits.add(p.delay) : null);
      expect(out, isA<FeedbackDone>());
      expect(sleeps, [const Duration(seconds: 5)]);
      expect(waits, sleeps);
      expect(repo.confirmed.map((r) => r.toJson()), everyElement({'speed_rating': 5, 'quality_rating': 4}));
      expect(repo.confirmed, hasLength(2));
    });

    test('lost response: resend answered 409 current_status CLOSED_VERIFIED → done (reload)', () async {
      repo.confirmReplies
        ..add(const Problem.network())
        ..add(problem(409, FeedbackProblemCodes.ticketInvalidTransition, extra: {'current_status': 'CLOSED_VERIFIED'}));
      final out = await flow().run();
      expect(out, isA<FeedbackDone>());
      expect((out as FeedbackDone).detail, isNull);
    });

    test('lost response across "Try again": a second run counts as a resend', () async {
      repo.confirmReplies
        ..addAll(List.filled(4, problem(503, 'SERVICE_UNAVAILABLE')))
        ..add(problem(409, FeedbackProblemCodes.ticketInvalidTransition, extra: {'current_status': 'CLOSED_VERIFIED'}));
      final f = flow();
      expect(await f.run(), isA<FeedbackFailed>());
      expect(await f.run(), isA<FeedbackDone>());
    });

    test('first send 409 TICKET_INVALID_TRANSITION → conflict (not success)', () async {
      repo.confirmReplies.add(problem(409, FeedbackProblemCodes.ticketInvalidTransition, extra: {'current_status': 'CLOSED_VERIFIED'}));
      expect(await flow().run(), isA<FeedbackConflict>());
    });

    test('403 NOT_TICKET_REPORTER → not reporter', () async {
      repo.confirmReplies.add(problem(403, FeedbackProblemCodes.notTicketReporter));
      expect(await flow().run(), isA<FeedbackNotReporter>());
    });

    test('422 → failed with the problem (field errors), no retry', () async {
      repo.confirmReplies.add(problem(422, 'VALIDATION_FAILED'));
      final out = await flow().run() as FeedbackFailed;
      expect(out.problem!.code, 'VALIDATION_FAILED');
      expect(out.retryable, isFalse);
      expect(repo.confirmed, hasLength(1));
    });
  });

  group('DisputeFlow', () {
    late ScriptedUploader uploader;
    setUp(() => uploader = ScriptedUploader());

    DisputeFlow flow() =>
        DisputeFlow(repo: repo, uploader: uploader, ticketId: ticket, reason: 'Back again', bytes: Uint8List(3), sleep: sleep);

    test('upload URL → PUT → dispute with that key', () async {
      final out = await flow().run();
      expect((out as FeedbackDone).dispute!.status, 'OPEN');
      expect(uploader.urls, ['u1']);
      expect(repo.disputed.single.toJson(), {'reason': 'Back again', 'media_key': 'uploads/me/1.jpg'});
    });

    test('expired URL → new URL once, then an upload error', () async {
      uploader.replies.addAll([const MediaUploadExpired(), null]);
      expect(await flow().run(), isA<FeedbackDone>());
      expect(repo.urlCalls, 2);

      repo.urlCalls = 0;
      uploader.replies.addAll([const MediaUploadExpired(), const MediaUploadExpired()]);
      final out = await flow().run();
      expect((out as FeedbackFailed).uploadFailed, isTrue);
      expect(repo.urlCalls, 2);
    });

    test('MEDIA_KEY_NOT_OWNED → new URL + upload, resend once, then an error', () async {
      repo.disputeReplies.add(problem(403, FeedbackProblemCodes.mediaKeyNotOwned));
      expect(await flow().run(), isA<FeedbackDone>());
      expect(repo.disputed.map((d) => d.mediaKey), ['uploads/me/1.jpg', 'uploads/me/2.jpg']);

      repo.disputeReplies.addAll([
        problem(403, FeedbackProblemCodes.mediaKeyNotOwned),
        problem(403, FeedbackProblemCodes.mediaKeyNotOwned),
      ]);
      final out = await flow().run();
      expect((out as FeedbackFailed).problem!.code, FeedbackProblemCodes.mediaKeyNotOwned);
    });

    test('409 DISPUTE_EXISTS on the first send → exists', () async {
      repo.disputeReplies.add(problem(409, FeedbackProblemCodes.disputeExists));
      expect(await flow().run(), isA<FeedbackDisputeExists>());
    });

    test('lost response: resend answered DISPUTE_EXISTS → done', () async {
      repo.disputeReplies.addAll([const Problem.network(), problem(409, FeedbackProblemCodes.disputeExists)]);
      final out = await flow().run();
      expect(out, isA<FeedbackDone>());
      expect((out as FeedbackDone).dispute, isNull);
    });

    test('lost response: resend answered 409 current_status DISPUTED_ESCALATED → done', () async {
      repo.disputeReplies.addAll([
        problem(503, 'SERVICE_UNAVAILABLE'),
        problem(409, FeedbackProblemCodes.ticketInvalidTransition, extra: {'current_status': 'DISPUTED_ESCALATED'}),
      ]);
      expect(await flow().run(), isA<FeedbackDone>());
    });

    test('409 TICKET_INVALID_TRANSITION on the first send → conflict', () async {
      repo.disputeReplies.add(problem(409, FeedbackProblemCodes.ticketInvalidTransition, extra: {'current_status': 'CLOSED_AUTO'}));
      final out = await flow().run();
      expect((out as FeedbackConflict).currentStatus, 'CLOSED_AUTO');
    });

    test('"Try again" keeps the uploaded key (no second upload)', () async {
      repo.disputeReplies.addAll(List.filled(4, problem(503, 'SERVICE_UNAVAILABLE')));
      final f = flow();
      expect(await f.run(), isA<FeedbackFailed>());
      expect(await f.run(), isA<FeedbackDone>());
      expect(uploader.urls, hasLength(1));
      expect(repo.urlCalls, 1);
    });

    test('403 NOT_TICKET_REPORTER on the upload URL → not reporter', () async {
      repo.urlReplies.add(problem(403, FeedbackProblemCodes.notTicketReporter));
      expect(await flow().run(), isA<FeedbackNotReporter>());
      expect(uploader.urls, isEmpty);
    });

    test('503 on the upload URL waits and asks again', () async {
      repo.urlReplies.add(problem(503, 'SERVICE_UNAVAILABLE', retryAfter: 3));
      expect(await flow().run(), isA<FeedbackDone>());
      expect(sleeps, [const Duration(seconds: 3)]);
    });
  });
}
