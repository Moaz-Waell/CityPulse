import 'dart:async';

import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/media/image_quality.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_submit_flow.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_capture_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_status_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_submit_controller.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../../../helpers/fake_session.dart';
import '../kyc_fakes.dart';
import '../kyc_test_app.dart';

/// Container-level tests (no widgets): the same fakes as the screen tests.
void main() {
  late KycTestApp app;
  late SessionHarness h;
  late StreamController<PushEvent> pushes;
  late List<Completer<void>> waits;

  Future<void> start({KycStatus kyc = KycStatus.unverified, StillDecoder? decoder}) async {
    app = KycTestApp(sessionKyc: kyc, decoder: decoder);
    pushes = StreamController<PushEvent>.broadcast();
    waits = [];
    app.pollTiming = KycPollTiming(
      delay: (d) {
        final c = Completer<void>();
        waits.add(c);
        return c.future;
      },
    );
    h = SessionHarness(
      identity: app.identity.handle,
      overrides: [...app.overrides, pushEventsProvider.overrideWith((ref) => pushes.stream)],
    );
    await h.restore();
    await h.session.login(testPhone, testPassword);
  }

  KycCaptureController capture() => h.container.read(kycCaptureControllerProvider.notifier);

  Future<void> fillPhotos() async {
    await capture().accept(KycDocument.idFront, 'cache/1.jpg');
    await capture().accept(KycDocument.idBack, 'cache/2.jpg');
    await capture().accept(KycDocument.selfie, 'cache/3.jpg', blinkCompletedAt: DateTime.now().toUtc());
  }

  group('capture', () {
    test('a good still is compressed and kept; the raw file is moved then deleted', () async {
      await start();
      expect(await capture().accept(KycDocument.idFront, 'cache/CAP1.jpg'), isNull);
      expect(h.container.read(kycCaptureControllerProvider).images[KycDocument.idFront], Fixtures.png);
      expect(app.store.adopted, ['cache/CAP1.jpg']);
      expect(app.store.deleted, ['kyc/1.jpg']);
    });

    test('dark / blurry / small stills → issue, nothing kept, file deleted', () async {
      for (final (decoder, issue) in [
        (fakeStillDecoder(sample: Fixtures.dark()), QualityIssue.tooDark),
        (fakeStillDecoder(sample: Fixtures.blurry()), QualityIssue.tooBlurry),
        (fakeStillDecoder(width: 1000, height: 700), QualityIssue.tooSmall),
      ]) {
        await start(decoder: decoder);
        expect(await capture().accept(KycDocument.idBack, 'cache/x.jpg'), issue);
        expect(h.container.read(kycCaptureControllerProvider).images, isEmpty);
        expect(app.store.deleted, hasLength(1));
      }
    });

    test('selfie keeps the blink time; retaking the selfie drops it; clear() empties and deletes the folder', () async {
      await start();
      await fillPhotos();
      expect(h.container.read(kycCaptureControllerProvider).complete, isTrue);
      capture().retake(KycDocument.selfie);
      expect(h.container.read(kycCaptureControllerProvider).blinkCompletedAt, isNull);
      await capture().clear();
      expect(h.container.read(kycCaptureControllerProvider).images, isEmpty);
      expect(app.store.clears, 1);
    });
  });

  group('submit', () {
    test('202 → session refreshed once (hub shows "Waiting for review"), photos cleared', () async {
      await start();
      await fillPhotos();
      app.identity.kyc = KycStatus.pending;
      final outcome = await h.container.read(kycSubmitControllerProvider.notifier).submit();
      expect(outcome, isA<KycSubmitted>());
      expect(app.identity.refreshCalls, 1);
      expect(h.state.kycStatus, KycStatus.pending);
      expect(h.container.read(kycCaptureControllerProvider).images, isEmpty);
    });

    test('409 KYC_ALREADY_VERIFIED → refresh (D7-2); 409 KYC_IN_PROGRESS → no refresh', () async {
      await start();
      await fillPhotos();
      app.repo.uploadUrlReplies.add(const Problem(code: 'KYC_ALREADY_VERIFIED', title: '', status: 409));
      expect(await h.container.read(kycSubmitControllerProvider.notifier).submit(), isA<KycAlreadyVerified>());
      expect(app.identity.refreshCalls, 1);

      await start();
      await fillPhotos();
      app.repo.uploadUrlReplies.add(const Problem(code: 'KYC_IN_PROGRESS', title: '', status: 409));
      expect(await h.container.read(kycSubmitControllerProvider.notifier).submit(), isA<KycAlreadyInProgress>());
      expect(app.identity.refreshCalls, 0);
    });

    test('503 with Retry-After → the controller waits what the server says, same kyc_record_id', () async {
      await start();
      await fillPhotos();
      app.repo.submitReplies.addAll([
        const Problem(code: ProblemCodes.serviceUnavailable, title: '', status: 503, retryable: true, retryAfter: 5),
        const Problem(code: ProblemCodes.serviceUnavailable, title: '', status: 503, retryable: true),
      ]);
      expect(await h.container.read(kycSubmitControllerProvider.notifier).submit(), isA<KycSubmitted>());
      expect(app.sleeps, [const Duration(seconds: 5), const Duration(seconds: 2)], reason: 'Retry-After first, then the default back-off');
      expect(app.repo.submittedIds.toSet(), hasLength(1));
    });

    test('blink too old → selfie dropped for a retake, nothing uploaded', () async {
      await start();
      await capture().accept(KycDocument.idFront, 'a');
      await capture().accept(KycDocument.idBack, 'b');
      await capture().accept(KycDocument.selfie, 'c', blinkCompletedAt: DateTime.now().toUtc().subtract(const Duration(minutes: 9)));
      expect(await h.container.read(kycSubmitControllerProvider.notifier).submit(), isA<KycSelfieTooOld>());
      expect(app.uploader.uploads, isEmpty);
      expect(h.container.read(kycCaptureControllerProvider).has(KycDocument.selfie), isFalse);
      expect(h.container.read(kycCaptureControllerProvider).has(KycDocument.idFront), isTrue);
    });
  });

  group('status', () {
    test('VERIFIED (seen twice) → refresh() exactly once → done', () async {
      await start(kyc: KycStatus.pending);
      app.repo.statusReplies.addAll([const KycStatusResult(status: KycStatus.verified), const KycStatusResult(status: KycStatus.verified)]);
      app.identity.kyc = KycStatus.verified;
      final sub = h.container.listen(kycStatusControllerProvider, (_, _) {});
      await pumpEventQueue();
      h.container.read(kycStatusControllerProvider.notifier).poke();
      await pumpEventQueue();
      expect(app.identity.refreshCalls, 1);
      expect(h.container.read(kycStatusControllerProvider).done, isTrue);
      sub.close();
    });

    test('VERIFIED but the refreshed token still says PENDING → refreshFailed; Try again refreshes again', () async {
      await start(kyc: KycStatus.pending);
      app.repo.statusReplies.add(const KycStatusResult(status: KycStatus.verified));
      final sub = h.container.listen(kycStatusControllerProvider, (_, _) {});
      await pumpEventQueue();
      expect(h.container.read(kycStatusControllerProvider).refreshFailed, isTrue);
      app.identity.kyc = KycStatus.verified;
      await h.container.read(kycStatusControllerProvider.notifier).retryRefresh();
      expect(app.identity.refreshCalls, 2);
      expect(h.container.read(kycStatusControllerProvider).done, isTrue);
      sub.close();
    });

    test('a KYC push polls at once instead of waiting 3 s', () async {
      await start(kyc: KycStatus.pending);
      app.repo.statusReplies.addAll([
        const KycStatusResult(status: KycStatus.pending),
        const KycStatusResult(status: KycStatus.rejected, rejectionCode: KycRejectionCode.idUnreadable),
      ]);
      final sub = h.container.listen(kycStatusControllerProvider, (_, _) {});
      await pumpEventQueue();
      expect(app.repo.statusCalls, 1);
      expect(waits, hasLength(1), reason: 'waiting for the 3 s poll');
      pushes.add(const PushEvent(template: PushTemplate.kycRejected, opened: false, rejectionCode: 'ID_UNREADABLE'));
      await pumpEventQueue();
      expect(app.repo.statusCalls, 2);
      expect(waits.first.isCompleted, isFalse, reason: 'the 3 s delay did not elapse');
      expect(h.container.read(kycStatusControllerProvider).result?.rejectionCode, KycRejectionCode.idUnreadable);
      expect(app.identity.refreshCalls, 0);
      sub.close();
    });

    test('leaving the screen stops polling', () async {
      await start(kyc: KycStatus.pending);
      final sub = h.container.listen(kycStatusControllerProvider, (_, _) {});
      await pumpEventQueue();
      sub.close();
      await pumpEventQueue();
      await pumpEventQueue();
      final calls = app.repo.statusCalls;
      for (final w in waits) {
        if (!w.isCompleted) w.complete();
      }
      await pumpEventQueue();
      expect(app.repo.statusCalls, calls);
    });
  });
}
