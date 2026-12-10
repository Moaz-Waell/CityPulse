import 'package:citypulse_mobile/core/media/image_compressor.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/crew_work_orders/data/work_orders_api.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_flows.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/completion_controller.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/crew_providers.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/work_order_detail_controller.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/work_orders_controller.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import '../crew_fakes.dart';

/// Lets queued microtasks and fake I/O finish.
Future<void> idle() async {
  for (var i = 0; i < 5; i++) {
    await Future<void>.delayed(Duration.zero);
  }
}

void main() {
  late FakeWorkOrdersRepository repo;
  late FakeUploader uploader;
  late FakePositions positions;
  late DateTime now;
  late List<Duration> sleeps;
  late List<String> compressed;
  late ProviderContainer container;

  setUp(() {
    repo = FakeWorkOrdersRepository();
    uploader = FakeUploader();
    now = DateTime.utc(2026, 12, 9, 10);
    positions = FakePositions(current: fixAt(now, lat: 30.0446));
    sleeps = [];
    compressed = [];
    container = ProviderContainer(
      overrides: [
        workOrdersRepositoryProvider.overrideWithValue(repo),
        completionUploaderProvider.overrideWithValue(uploader),
        crewPositionsProvider.overrideWithValue(positions),
        crewClockProvider.overrideWithValue(() => now),
        crewSleepProvider.overrideWithValue((d) async => sleeps.add(d)),
        crewFixWaitProvider.overrideWithValue(const Duration(milliseconds: 40)),
        completionPhotoFilesProvider.overrideWithValue(
          CompletionPhotoFiles(size: (path) async => (width: 4000, height: 3000), delete: (_) async {}),
        ),
        imageCompressorProvider.overrideWithValue(
          ImageCompressor(
            compress:
                (
                  path, {
                  required minWidth,
                  required minHeight,
                  required quality,
                  required format,
                  required keepExif,
                  required autoCorrectionAngle,
                }) async {
                  compressed.add('$path q$quality');
                  return tinyJpeg;
                },
          ),
        ),
      ],
    );
    addTearDown(container.dispose);
  });

  group('work-order list (R1)', () {
    test('loads with the current position; a refresh asks again', () async {
      container.listen(crewWorkOrdersProvider, (_, _) {});
      await idle();
      final s = container.read(crewWorkOrdersProvider);
      expect(s.items, hasLength(1));
      expect(repo.mineCalls.single, (lat: 30.0446, lng: 31.2357));
      repo.items = [order(), order(id: woB, ticketId: ticketB, distanceM: 1200)];
      await container.read(crewWorkOrdersProvider.notifier).refresh();
      expect(container.read(crewWorkOrdersProvider).items, hasLength(2));
      expect(repo.mineCalls, hasLength(2));
    });

    test('no fix → mine without lat/lng', () async {
      positions.current = null;
      container.listen(crewWorkOrdersProvider, (_, _) {});
      await idle();
      expect(repo.mineCalls.single, (lat: null, lng: null));
      expect(container.read(crewWorkOrdersProvider).items, hasLength(1));
    });

    test('a problem keeps the last items and is shown', () async {
      container.listen(crewWorkOrdersProvider, (_, _) {});
      await idle();
      repo.mineReplies.add(() => throw problem(503, 'SERVICE_UNAVAILABLE', retryable: true, retryAfter: 7));
      await container.read(crewWorkOrdersProvider.notifier).refresh();
      final s = container.read(crewWorkOrdersProvider);
      expect(s.items, hasLength(1));
      expect(s.problem?.retryAfter, 7);
    });
  });

  group('detail (R2)', () {
    void open([String id = woA]) => container.listen(workOrderDetailProvider(id), (_, _) {});

    test('cold start (from a push): refetches mine, then the ticket', () async {
      open();
      await idle();
      final s = container.read(workOrderDetailProvider(woA));
      expect(s.order?.id, woA);
      expect(s.ticket?.id, ticketA);
      expect(repo.mineCalls, hasLength(1));
      expect(repo.ticketCalls, [ticketA]);
    });

    test('id not in mine → "no longer assigned"', () async {
      open(woB);
      await idle();
      expect(container.read(workOrderDetailProvider(woB)).notAssigned, isTrue);
    });

    test('Start travel → EN_ROUTE (status + ticket history reloaded)', () async {
      open();
      await idle();
      final event = await container.read(workOrderDetailProvider(woA).notifier).act();
      expect(event, DetailEvent.changed);
      expect(repo.statusCalls.single.$2.wire, 'START_TRAVEL');
      expect(container.read(workOrderDetailProvider(woA)).order?.ticketStatus, 'EN_ROUTE');
      expect(container.read(workOrderDetailProvider(woA)).order?.location, pinA, reason: 'item fields kept');
      expect(repo.ticketCalls, hasLength(2));
    });

    test('409 → reload and "This job changed"', () async {
      open();
      await idle();
      repo.items = [order(ticketStatus: 'IN_PROGRESS')];
      repo.statusReplies.add(() => throw conflict('IN_PROGRESS'));
      final event = await container.read(workOrderDetailProvider(woA).notifier).act();
      expect(event, DetailEvent.conflictRefreshed);
      expect(container.read(workOrderDetailProvider(woA)).order?.ticketStatus, 'IN_PROGRESS');
    });

    test('lost response: resend answered 409 current_status = target → changed (reloaded)', () async {
      open();
      await idle();
      repo.items = [order(ticketStatus: 'EN_ROUTE')];
      repo.statusReplies
        ..add(() => throw const Problem.network())
        ..add(() => throw conflict('EN_ROUTE'));
      final event = await container.read(workOrderDetailProvider(woA).notifier).act();
      expect(event, DetailEvent.changed);
      expect(sleeps, [const Duration(seconds: 2)]);
      expect(container.read(workOrderDetailProvider(woA)).order?.ticketStatus, 'EN_ROUTE');
    });

    test('403 NOT_ASSIGNED_CREW → notAssigned', () async {
      open();
      await idle();
      repo.statusReplies.add(() => throw problem(403, 'NOT_ASSIGNED_CREW'));
      expect(await container.read(workOrderDetailProvider(woA).notifier).act(), DetailEvent.notAssigned);
      expect(container.read(workOrderDetailProvider(woA)).notAssigned, isTrue);
    });
  });

  group('completion (R3–R5)', () {
    late FakeCamera camera;

    setUp(() {
      camera = FakeCamera();
      repo.items = [order(ticketStatus: 'IN_PROGRESS')];
    });

    Completion ctl() => container.read(completionProvider(woA).notifier);

    Future<Completion> open() async {
      container.listen(completionProvider(woA), (_, _) {});
      await idle();
      return ctl();
    }

    CompletionState state() => container.read(completionProvider(woA));

    test('happy path: fresh fix at the shutter → upload → 200 RESOLVED → done, item removed', () async {
      container.listen(crewWorkOrdersProvider, (_, _) {});
      final c = await open();
      positions.emit(fixAt(now.subtract(const Duration(seconds: 2)), acc: 6));
      await idle();
      expect(state().hint.state.name, 'inside');
      await c.shoot(camera.takePicture);
      expect(state().phase, CompletionPhase.done);
      final body = repo.completeCalls.single.$2;
      expect(body['captured_at'], '2026-12-09T10:00:00.000Z');
      expect(body['capture_location'], {'lat': 30.0444, 'lng': 31.2357, 'accuracy_m': 6.0});
      expect(compressed.single, 'cache/completion1.jpg q80');
      expect(container.read(crewWorkOrdersProvider).items, isEmpty);
    });

    test('OUTSIDE_GEOFENCE → failed with distance_m; Retake returns to the camera', () async {
      final c = await open();
      positions.emit(fixAt(now, lat: 30.04512));
      await idle();
      expect(state().hint.state.name, 'outside');
      repo.completeReplies.add(() => throw problem(422, 'OUTSIDE_GEOFENCE', extra: {'distance_m': 80.1}));
      await c.shoot(camera.takePicture);
      expect(state().phase, CompletionPhase.failed);
      expect((state().outcome! as CompletionOutsideGeofence).distanceM, 80.1);
      c.retake();
      expect(state().phase, CompletionPhase.aiming);
      expect(state().photo, isNull);
    });

    test('PHOTO_TOO_OLD → failed, retake offered', () async {
      final c = await open();
      positions.emit(fixAt(now));
      await idle();
      repo.completeReplies.add(() => throw problem(422, 'PHOTO_TOO_OLD'));
      await c.shoot(camera.takePicture);
      expect(state().outcome, isA<CompletionPhotoTooOld>());
      expect(state().canRetake, isTrue);
    });

    test('stale fix: waits for a fresh one (one-shot fix) and sends that', () async {
      final c = await open();
      positions
        ..emit(fixAt(now.subtract(const Duration(seconds: 30)), lat: 30.0450))
        ..current = fixAt(now.add(const Duration(seconds: 1)), acc: 4);
      await idle();
      await c.shoot(camera.takePicture);
      expect(positions.currentCalls, greaterThanOrEqualTo(1));
      expect(state().phase, CompletionPhase.done);
      expect((repo.completeCalls.single.$2['capture_location']! as Map)['accuracy_m'], 4.0);
    });

    test('stale fix and no fresh one within the wait → "Waiting for GPS", nothing sent', () async {
      final c = await open();
      positions
        ..emit(fixAt(now.subtract(const Duration(seconds: 30))))
        ..current = null;
      await idle();
      await c.shoot(camera.takePicture);
      expect(state().phase, CompletionPhase.noFix);
      expect(repo.completeCalls, isEmpty);
      expect(repo.slotCalls, 0);
    });

    test('a mocked fix blocks the shutter (R-11): nothing captured or sent', () async {
      final c = await open();
      positions.emit(fixAt(now, mocked: true));
      await idle();
      expect(state().hint.state.name, 'mocked');
      expect(state().shutterEnabled, isFalse);
      await c.shoot(camera.takePicture);
      expect(camera.pictures, 0);
      expect(repo.completeCalls, isEmpty);
    });

    test('lost response: resend answered 409 RESOLVED → done', () async {
      final c = await open();
      positions.emit(fixAt(now));
      await idle();
      repo.completeReplies
        ..add(() => throw const Problem.network())
        ..add(() => throw conflict('RESOLVED'));
      await c.shoot(camera.takePicture);
      expect(state().phase, CompletionPhase.done);
      expect(sleeps, [const Duration(seconds: 2)]);
    });

    test('409 on the first send → conflict phase (back to the refreshed detail)', () async {
      final c = await open();
      positions.emit(fixAt(now));
      await idle();
      repo.completeReplies.add(() => throw conflict('EN_ROUTE'));
      await c.shoot(camera.takePicture);
      expect(state().phase, CompletionPhase.conflict);
    });

    test('retryable failure → Try again resends without a new upload', () async {
      final c = await open();
      positions.emit(fixAt(now));
      await idle();
      for (var i = 0; i < 4; i++) {
        repo.completeReplies.add(() => throw problem(503, 'SERVICE_UNAVAILABLE', retryable: true));
      }
      await c.shoot(camera.takePicture);
      expect(state().phase, CompletionPhase.failed);
      expect(state().canTryAgain, isTrue);
      await c.tryAgain();
      expect(state().phase, CompletionPhase.done);
      expect(repo.slotCalls, 1);
    });

    test('opened for an unknown work order → notAssigned', () async {
      repo.items = [];
      await open();
      expect(state().phase, CompletionPhase.notAssigned);
    });
  });

  test('crewRefreshInterval defaults to 30 s', () {
    expect(container.read(crewRefreshIntervalProvider), const Duration(seconds: 30));
  });

  test('a pending shoot is not resent twice', () async {
    repo.items = [order(ticketStatus: 'IN_PROGRESS')];
    container.listen(completionProvider(woA), (_, _) {});
    await idle();
    positions.emit(fixAt(now));
    await idle();
    final c = container.read(completionProvider(woA).notifier);
    final camera = FakeCamera();
    await Future.wait([c.shoot(camera.takePicture), c.shoot(camera.takePicture)]);
    expect(camera.pictures, 1);
    expect(repo.completeCalls, hasLength(1));
  });
}
