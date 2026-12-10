import 'dart:async';

import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/civic_report/data/civic_intake_api.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_repository.dart';
import 'package:citypulse_mobile/features/my_tickets/data/feedback_api.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/feedback_flows.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/controllers/feedback_controllers.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/controllers/my_tickets_controller.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../civic_report/civic_fakes.dart';
import '../domain/feedback_flows_test.dart' show ScriptedRepo, ScriptedUploader, problem;

/// A repo whose confirm waits until [gate] completes (double-tap test).
class GatedRepo extends ScriptedRepo {
  final gate = Completer<void>();

  @override
  Future<TicketDetail> confirm(String ticketId, ConfirmationRequest request) async {
    await gate.future;
    return await super.confirm(ticketId, request);
  }
}

void main() {
  late ScriptedRepo repo;
  late ScriptedUploader uploader;
  late List<Duration> sleeps;
  late ProviderContainer c;
  late CivicHarness h;

  ProviderContainer make([ScriptedRepo? r]) {
    repo = r ?? ScriptedRepo();
    uploader = ScriptedUploader();
    sleeps = [];
    h = CivicHarness();
    c = ProviderContainer(
      overrides: [
        ...h.overrides(),
        feedbackRepositoryProvider.overrideWithValue(repo),
        civicMediaUploaderProvider.overrideWithValue(uploader),
        feedbackSleepProvider.overrideWithValue((d) async => sleeps.add(d)),
      ],
    );
    addTearDown(c.dispose);
    // Like the sheet / screen: the auto-dispose controllers stay alive while watched.
    c
      ..listen(confirmControllerProvider(ticketA), (_, _) {})
      ..listen(disputeControllerProvider(ticketA), (_, _) {})
      ..listen(feedbackBlockedProvider(ticketA), (_, _) {});
    return c;
  }

  /// Keeps the detail provider alive (like the detail screen).
  Future<void> watchDetail() async {
    c.listen(ticketDetailProvider(ticketA), (_, _) {});
    await eventually(() => h.api.detailCalls == 1);
  }

  group('ConfirmController', () {
    test('incomplete draft: nothing sent, errors shown', () async {
      make();
      final n = c.read(confirmControllerProvider(ticketA).notifier)..setSpeed(4);
      expect(await n.submit(), isNull);
      expect(c.read(confirmControllerProvider(ticketA)).showErrors, isTrue);
      expect(repo.confirmed, isEmpty);
    });

    test('happy path: one request, outcome Done, the detail is reloaded', () async {
      make();
      await watchDetail();
      final n = c.read(confirmControllerProvider(ticketA).notifier)
        ..setSpeed(5)
        ..setQuality(4)
        ..setComment(' fine ');
      final before = h.api.detailCalls;
      final out = await n.submit();
      expect(out, isA<FeedbackDone>());
      expect(repo.confirmed.single.toJson(), {'speed_rating': 5, 'quality_rating': 4, 'comment': 'fine'});
      await eventually(() => h.api.detailCalls > before);
    });

    test('double tap: the second submit while sending sends nothing', () async {
      final gated = GatedRepo();
      make(gated);
      final n = c.read(confirmControllerProvider(ticketA).notifier)
        ..setSpeed(3)
        ..setQuality(3);
      final first = n.submit();
      expect(c.read(confirmControllerProvider(ticketA)).sending, isTrue);
      expect(await n.submit(), isNull);
      gated.gate.complete();
      expect(await first, isA<FeedbackDone>());
      expect(gated.confirmed, hasLength(1));
    });

    test('NOT_TICKET_REPORTER blocks the actions for this ticket', () async {
      make();
      repo.confirmReplies.add(problem(403, FeedbackProblemCodes.notTicketReporter));
      final n = c.read(confirmControllerProvider(ticketA).notifier)
        ..setSpeed(1)
        ..setQuality(1);
      expect(await n.submit(), isA<FeedbackNotReporter>());
      expect(c.read(feedbackBlockedProvider(ticketA)), isTrue);
    });

    test('TICKET_INVALID_TRANSITION → conflict, the detail is reloaded', () async {
      make();
      await watchDetail();
      repo.confirmReplies.add(problem(409, FeedbackProblemCodes.ticketInvalidTransition, extra: {'current_status': 'CLOSED_AUTO'}));
      final n = c.read(confirmControllerProvider(ticketA).notifier)
        ..setSpeed(1)
        ..setQuality(1);
      final before = h.api.detailCalls;
      expect(await n.submit(), isA<FeedbackConflict>());
      await eventually(() => h.api.detailCalls > before);
    });

    test('final failure with Retry-After: "Wait N s" blocks Send, then clears', () async {
      make();
      repo.confirmReplies.addAll(List.filled(4, problem(503, 'SERVICE_UNAVAILABLE', retryAfter: 6)));
      final n = c.read(confirmControllerProvider(ticketA).notifier)
        ..setSpeed(2)
        ..setQuality(2);
      final out = await n.submit();
      expect(out, isA<FeedbackFailed>());
      await Future<void>.delayed(Duration.zero);
      expect(sleeps.last, const Duration(seconds: 6));
      expect(c.read(confirmControllerProvider(ticketA)).waiting, isNull);
      expect(c.read(confirmControllerProvider(ticketA)).failure, isNotNull);
    });
  });

  group('DisputeController', () {
    Future<DisputeController> toReview() async {
      final n = c.read(disputeControllerProvider(ticketA).notifier)
        ..setReason('Back again')
        ..next();
      expect(c.read(disputeControllerProvider(ticketA)).step, DisputeStep.camera);
      await n.shoot(() async => 'cache/shot.jpg');
      expect(c.read(disputeControllerProvider(ticketA)).step, DisputeStep.review);
      return n;
    }

    test('reason required before the camera', () {
      make();
      final n = c.read(disputeControllerProvider(ticketA).notifier)..next();
      expect(c.read(disputeControllerProvider(ticketA)).step, DisputeStep.reason);
      expect(c.read(disputeControllerProvider(ticketA)).showErrors, isTrue);
      n.setReason('x' * 501);
      expect(c.read(disputeControllerProvider(ticketA)).reasonTooLong, isTrue);
    });

    test('upload + submit: DISPUTE upload URL, PUT, then {reason, media_key}', () async {
      make();
      final n = await toReview();
      expect(await n.send(), isA<FeedbackDone>());
      expect(repo.urlCalls, 1);
      expect(uploader.urls, ['u1']);
      expect(repo.disputed.single.toJson(), {'reason': 'Back again', 'media_key': 'uploads/me/1.jpg'});
      expect(c.read(disputeControllerProvider(ticketA)).step, DisputeStep.done);
    });

    test('expired URL retry: new URL once, then sent', () async {
      make();
      final n = await toReview();
      uploader.replies.add(const MediaUploadExpired());
      expect(await n.send(), isA<FeedbackDone>());
      expect(repo.urlCalls, 2);
    });

    test('upload failure → back on review with the failure; Try again keeps nothing stale', () async {
      make();
      final n = await toReview();
      uploader.replies.add(const MediaUploadFailed(statusCode: 500));
      final out = await n.send();
      expect(out, isA<FeedbackFailed>());
      final s = c.read(disputeControllerProvider(ticketA));
      expect(s.step, DisputeStep.review);
      expect(s.failure!.uploadFailed, isTrue);
      expect(await n.send(), isA<FeedbackDone>());
    });

    test('DISPUTE_EXISTS → exists outcome, the detail is reloaded', () async {
      make();
      await watchDetail();
      final n = await toReview();
      repo.disputeReplies.add(problem(409, FeedbackProblemCodes.disputeExists));
      final before = h.api.detailCalls;
      expect(await n.send(), isA<FeedbackDisputeExists>());
      await eventually(() => h.api.detailCalls > before);
    });

    test('NOT_TICKET_REPORTER on the upload URL → blocked', () async {
      make();
      final n = await toReview();
      repo.urlReplies.add(problem(403, FeedbackProblemCodes.notTicketReporter));
      expect(await n.send(), isA<FeedbackNotReporter>());
      expect(c.read(feedbackBlockedProvider(ticketA)), isTrue);
    });

    test('retake drops the shot; a new shot means a new upload', () async {
      make();
      final n = await toReview();
      n.retake();
      expect(c.read(disputeControllerProvider(ticketA)).photo, isNull);
      await n.shoot(() async => 'cache/shot2.jpg');
      expect(await n.send(), isA<FeedbackDone>());
      expect(repo.urlCalls, 1);
    });

    test('a failing takePicture stays on the camera', () async {
      make();
      final n = c.read(disputeControllerProvider(ticketA).notifier)
        ..setReason('r')
        ..next();
      await n.shoot(() async => throw const Problem.network());
      expect(c.read(disputeControllerProvider(ticketA)).step, DisputeStep.camera);
    });
  });
}

/// Polls [done] (real async I/O of the fake HTTP adapter) for up to 2 s.
Future<void> eventually(bool Function() done) async {
  for (var i = 0; i < 200 && !done(); i++) {
    await Future<void>.delayed(const Duration(milliseconds: 10));
  }
  expect(done(), isTrue);
}
