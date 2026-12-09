import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_flows.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_orders_repository.dart';
import 'package:flutter_test/flutter_test.dart';

import '../crew_fakes.dart';

void main() {
  late FakeWorkOrdersRepository repo;
  late FakeUploader uploader;
  late List<Duration> sleeps;

  setUp(() {
    repo = FakeWorkOrdersRepository();
    uploader = FakeUploader();
    sleeps = [];
  });

  Future<void> sleep(Duration d) async => sleeps.add(d);

  group('waitBeforeRetry (§18)', () {
    test('back-off 2, 4, 8 s; a longer Retry-After wins; capped at 30 s', () {
      final p = problem(503, 'SERVICE_UNAVAILABLE', retryable: true);
      expect(waitBeforeRetry(0, p), const Duration(seconds: 2));
      expect(waitBeforeRetry(1, p), const Duration(seconds: 4));
      expect(waitBeforeRetry(2, p), const Duration(seconds: 8));
      expect(waitBeforeRetry(0, problem(503, 'SERVICE_UNAVAILABLE', retryAfter: 5)), const Duration(seconds: 5));
      expect(waitBeforeRetry(0, problem(503, 'SERVICE_UNAVAILABLE', retryAfter: 120)), const Duration(seconds: 30));
    });

    test('only 503, 429 and network errors wait', () {
      expect(isWaitable(problem(503, 'SERVICE_UNAVAILABLE')), isTrue);
      expect(isWaitable(problem(429, 'RATE_LIMITED')), isTrue);
      expect(isWaitable(const Problem.network()), isTrue);
      expect(isWaitable(problem(500, 'INTERNAL_ERROR', retryable: true)), isFalse);
      expect(isWaitable(conflict('EN_ROUTE')), isFalse);
    });
  });

  group('StatusActionFlow', () {
    StatusActionFlow flow() => StatusActionFlow(repo, sleep: sleep);

    test('200 → changed with the new WorkOrderOut', () async {
      final out = await flow().run(woA, WorkOrderStatusAction.startTravel);
      expect(out, isA<StatusChanged>());
      expect((out as StatusChanged).order?.ticketStatus, 'EN_ROUTE');
      expect(repo.statusCalls.single, (woA, WorkOrderStatusAction.startTravel));
    });

    test('409 on the first try → conflict with current_status', () async {
      repo.statusReplies.add(() => throw conflict('IN_PROGRESS'));
      final out = await flow().run(woA, WorkOrderStatusAction.startTravel);
      expect(out, isA<StatusConflict>());
      expect((out as StatusConflict).currentStatus, 'IN_PROGRESS');
    });

    test('403 NOT_ASSIGNED_CREW → not assigned', () async {
      repo.statusReplies.add(() => throw problem(403, 'NOT_ASSIGNED_CREW'));
      expect(await flow().run(woA, WorkOrderStatusAction.startWork), isA<StatusNotAssigned>());
    });

    test('503 → waits and resends the same action', () async {
      repo.statusReplies.add(() => throw problem(503, 'SERVICE_UNAVAILABLE', retryable: true, retryAfter: 3));
      final out = await flow().run(woA, WorkOrderStatusAction.startTravel);
      expect(out, isA<StatusChanged>());
      expect(sleeps, [const Duration(seconds: 3)]);
      expect(repo.statusCalls, hasLength(2));
    });

    test('lost response: a retry answered 409 with current_status = the target → success', () async {
      repo.statusReplies
        ..add(() => throw const Problem.network())
        ..add(() => throw conflict('EN_ROUTE'));
      final out = await flow().run(woA, WorkOrderStatusAction.startTravel);
      expect(out, isA<StatusChanged>());
      expect((out as StatusChanged).order, isNull, reason: 'the caller reloads the work order');
    });

    test('a retry answered 409 with another status is still a conflict', () async {
      repo.statusReplies
        ..add(() => throw const Problem.network())
        ..add(() => throw conflict('RESOLVED'));
      expect(await flow().run(woA, WorkOrderStatusAction.startTravel), isA<StatusConflict>());
    });

    test('three waits, then failed (retryable)', () async {
      for (var i = 0; i < 4; i++) {
        repo.statusReplies.add(() => throw problem(503, 'SERVICE_UNAVAILABLE', retryable: true));
      }
      final out = await flow().run(woA, WorkOrderStatusAction.startTravel);
      expect(out, isA<StatusFailed>());
      expect((out as StatusFailed).retryable, isTrue);
      expect(sleeps, hasLength(3));
    });
  });

  group('CompletionFlow', () {
    final capturedAt = DateTime.utc(2026, 12, 9, 10);
    final fix = fixAt(capturedAt.subtract(const Duration(seconds: 2)), acc: 7.5);
    final progress = <CompletionProgress>[];

    CompletionFlow flow() {
      progress.clear();
      return CompletionFlow(
        repo: repo,
        uploader: uploader,
        workOrderId: woA,
        ticketId: ticketA,
        bytes: tinyJpeg,
        fix: fix,
        capturedAt: capturedAt,
        sleep: sleep,
      );
    }

    test('happy path: upload URL → PUT → completion with the shutter fix and time', () async {
      final out = await flow().run(onProgress: progress.add);
      expect(out, isA<CompletionDone>());
      expect((out as CompletionDone).order?.ticketStatus, 'RESOLVED');
      expect(repo.slotCalls, 1);
      expect(uploader.keys, hasLength(1));
      final body = repo.completeCalls.single.$2;
      expect(body['media_key'], uploader.keys.single);
      expect(body['capture_location'], {'lat': 30.0444, 'lng': 31.2357, 'accuracy_m': 7.5});
      expect(body['captured_at'], '2026-12-09T10:00:00.000Z');
      expect(progress.whereType<CompletionUploading>(), isNotEmpty);
      expect(progress.last, isA<CompletionSending>());
    });

    test('OUTSIDE_GEOFENCE → distance_m from the problem', () async {
      repo.completeReplies.add(() => throw problem(422, 'OUTSIDE_GEOFENCE', extra: {'distance_m': 63.4}));
      final out = await flow().run();
      expect(out, isA<CompletionOutsideGeofence>());
      expect((out as CompletionOutsideGeofence).distanceM, 63.4);
    });

    test('PHOTO_TOO_OLD → retake', () async {
      repo.completeReplies.add(() => throw problem(422, 'PHOTO_TOO_OLD'));
      expect(await flow().run(), isA<CompletionPhotoTooOld>());
    });

    test('409 on the first send → conflict (reload the work order)', () async {
      repo.completeReplies.add(() => throw conflict('EN_ROUTE'));
      final out = await flow().run();
      expect(out, isA<CompletionConflict>());
      expect((out as CompletionConflict).currentStatus, 'EN_ROUTE');
    });

    test('403 NOT_ASSIGNED_CREW → not assigned', () async {
      repo.completeReplies.add(() => throw problem(403, 'NOT_ASSIGNED_CREW'));
      expect(await flow().run(), isA<CompletionNotAssigned>());
    });

    test('expired upload URL → new URL once, then the upload succeeds', () async {
      uploader.replies.add(() => throw const UploadExpired());
      final out = await flow().run();
      expect(out, isA<CompletionDone>());
      expect(repo.slotCalls, 2);
      expect(repo.completeCalls.single.$2['media_key'], uploader.keys.last);
    });

    test('expired twice → failed, retryable', () async {
      uploader.replies
        ..add(() => throw const UploadExpired())
        ..add(() => throw const UploadExpired());
      final out = await flow().run();
      expect(out, isA<CompletionFailed>());
      expect((out as CompletionFailed).retryable, isTrue);
      expect(repo.completeCalls, isEmpty);
    });

    test('MEDIA_KEY_NOT_OWNED → new URL + upload, resend once', () async {
      repo.completeReplies.add(() => throw problem(403, 'MEDIA_KEY_NOT_OWNED'));
      final out = await flow().run();
      expect(out, isA<CompletionDone>());
      expect(repo.slotCalls, 2);
      expect(repo.completeCalls.map((c) => c.$2['media_key']).toSet(), hasLength(2));
    });

    test('503 → waits (Retry-After) and resends the same body', () async {
      repo.completeReplies.add(() => throw problem(503, 'SERVICE_UNAVAILABLE', retryable: true, retryAfter: 6));
      final out = await flow().run(onProgress: progress.add);
      expect(out, isA<CompletionDone>());
      expect(sleeps, [const Duration(seconds: 6)]);
      expect(repo.completeCalls[0].$2, repo.completeCalls[1].$2);
      expect(repo.slotCalls, 1, reason: 'no new upload for a resend');
      expect(progress.whereType<CompletionWaiting>().single.delay, const Duration(seconds: 6));
    });

    test('lost response: a resend answered 409 current_status RESOLVED → done', () async {
      repo.completeReplies
        ..add(() => throw const Problem.network())
        ..add(() => throw conflict('RESOLVED'));
      final out = await flow().run();
      expect(out, isA<CompletionDone>());
      expect((out as CompletionDone).order, isNull);
    });

    test('"Try again" after a failed run reuses the upload; 409 RESOLVED then → done', () async {
      for (var i = 0; i < 4; i++) {
        repo.completeReplies.add(() => throw const Problem.network());
      }
      final f = flow();
      final first = await f.run();
      expect(first, isA<CompletionFailed>());
      expect((first as CompletionFailed).retryable, isTrue);
      repo.completeReplies.add(() => throw conflict('RESOLVED'));
      expect(await f.run(), isA<CompletionDone>());
      expect(repo.slotCalls, 1);
    });

    test('other 422 → failed, not retryable', () async {
      repo.completeReplies.add(() => throw problem(422, 'VALIDATION_FAILED'));
      final out = await flow().run();
      expect(out, isA<CompletionFailed>());
      expect((out as CompletionFailed).retryable, isFalse);
    });
  });
}
