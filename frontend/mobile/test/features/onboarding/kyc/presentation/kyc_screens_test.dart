import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/blink_detector.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_capture_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_routes.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../kyc_fakes.dart';
import '../kyc_test_app.dart';

final _t0 = DateTime.utc(2026, 12, 6, 12);
DateTime _at(int ms) => _t0.add(Duration(milliseconds: ms));

/// Steady, bright, sharp frames for [ms] → auto-capture.
Future<void> _steadyFrames(WidgetTester tester, FakeCaptureCamera cam, {int ms = 700}) async {
  for (var t = 0; t <= ms; t += 100) {
    await cam.emit(Fixtures.sharp(), _at(t));
    await tester.pump();
  }
}

void main() {
  group('intro', () {
    testWidgets('shows what you need + privacy line + SOS bar; opening it clears old photos', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.intro);
      expect(find.text('Your ID photos are encrypted and used only to verify you.'), findsOneWidget);
      expect(find.text('Your National ID card'), findsOneWidget);
      expect(find.text('Emergency SOS'), findsOneWidget);
      await tester.pump();
      expect(app.store.clears, 1);
    });

    for (final (status, target) in [
      (KycStatus.unverified, KycRoutes.idFront),
      (KycStatus.rejected, KycRoutes.idFront),
      (KycStatus.pending, KycRoutes.status),
    ]) {
      testWidgets('Start with ${status.wire} → $target', (tester) async {
        final app = KycTestApp();
        app.repo.statusReplies.add(KycStatusResult(status: status));
        await app.pump(tester, KycRoutes.intro);
        await tester.tap(find.text('Start'));
        await tester.pump();
        await tester.pump();
        expect(app.location, target);
      });
    }

    testWidgets('Start with VERIFIED → session refreshed → home', (tester) async {
      final app = KycTestApp();
      app.repo.statusReplies.add(const KycStatusResult(status: KycStatus.verified));
      await app.pump(tester, KycRoutes.intro);
      app.identity.kyc = KycStatus.verified;
      await tester.tap(find.text('Start'));
      await app.settle(tester);
      expect(app.identity.refreshCalls, 1);
      expect(app.location, '/home');
    });
  });

  group('ID capture', () {
    testWidgets('back camera, card frame; 600 ms steady → auto-capture → kept → ID back', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.idFront);
      await tester.pump();
      expect(app.camera.facing, CameraFacing.back);
      expect(find.text('Front of your ID'), findsWidgets);
      expect(find.text('Emergency SOS'), findsOneWidget, reason: 'SOS reachable on camera screens (D6-3)');

      await app.camera.emit(Fixtures.dark(), _at(0));
      await tester.pump();
      expect(find.text('More light needed'), findsOneWidget);

      final cam = app.camera;
      await _steadyFrames(tester, cam);
      await app.settle(tester);
      expect(cam.pictures, 1);
      expect(app.location, KycRoutes.idBack);
      final capture = app.harness.container.read(kycCaptureControllerProvider);
      expect(capture.has(KycDocument.idFront), isTrue);
      expect(app.store.deleted, ['kyc/1.jpg'], reason: 'raw camera file removed after compression');
    });

    testWidgets('manual shutter is always available', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.idBack);
      await tester.pump();
      final cam = app.camera;
      await tester.tap(find.bySemanticsLabel('Take photo'));
      await app.settle(tester);
      expect(cam.pictures, 1);
      expect(app.location, KycRoutes.selfie);
    });

    testWidgets('a still that is too small → "Retake" with the reason; Retake restarts the camera checks', (tester) async {
      final app = KycTestApp(decoder: fakeStillDecoder(width: 1024, height: 768));
      await app.pump(tester, KycRoutes.idFront);
      await tester.pump();
      await tester.tap(find.bySemanticsLabel('Take photo'));
      await tester.pump();
      await tester.pump();
      expect(find.text('The photo is too small. Retake it.'), findsOneWidget);
      expect(app.location, KycRoutes.idFront);
      expect(app.harness.container.read(kycCaptureControllerProvider).has(KycDocument.idFront), isFalse);
      expect(app.store.deleted, hasLength(1), reason: 'refused photo deleted too');

      await tester.tap(find.text('Retake'));
      await tester.pump();
      expect(app.camera.streaming, isTrue);
    });

    testWidgets('camera permission denied → explanation + Open settings (no crash)', (tester) async {
      final app = KycTestApp()..cameraInitError = const CameraUnavailable(denied: true);
      await app.pump(tester, KycRoutes.idFront);
      await app.settle(tester);
      expect(find.text('Allow camera access to take the ID photos and the selfie.'), findsOneWidget);
      expect(find.text('Open settings'), findsOneWidget);
      expect(find.text('Emergency SOS'), findsOneWidget);
    });

    testWidgets('no camera at all → error state with Try again', (tester) async {
      final app = KycTestApp()..cameraInitError = const CameraUnavailable();
      await app.pump(tester, KycRoutes.idFront);
      await app.settle(tester);
      expect(find.text('The camera is not available.'), findsOneWidget);
    });

    testWidgets('close (×) cancels: photos cleared, back to the hub', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.idFront);
      await tester.pump();
      await tester.tap(find.byTooltip('Close'));
      await tester.pump();
      await tester.pump();
      expect(app.location, '/onboarding');
      expect(app.store.clears, greaterThanOrEqualTo(1));
    });
  });

  group('selfie', () {
    testWidgets('front camera; blink then 1 s open → still taken → review, blink time kept', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.selfie);
      await tester.pump();
      expect(app.camera.facing, CameraFacing.front);
      expect(find.text('Blink slowly'), findsOneWidget);
      expect(
        tester.widget<Semantics>(find.bySemanticsLabel('Take photo').first).properties.enabled,
        isFalse,
        reason: 'no shutter before the blink',
      );

      app.faces.next = const [];
      await app.camera.emit(Fixtures.sharp(), _at(0));
      await tester.pump();
      expect(find.text('Keep only your face in the oval'), findsOneWidget);

      app.faces.next = const [FaceSample(leftEyeOpen: 0.9, rightEyeOpen: 0.9)];
      await app.camera.emit(Fixtures.sharp(), _at(100));
      app.faces.next = const [FaceSample(leftEyeOpen: 0.1, rightEyeOpen: 0.1)];
      await app.camera.emit(Fixtures.sharp(), _at(300));
      app.faces.next = const [FaceSample(leftEyeOpen: 0.9, rightEyeOpen: 0.9)];
      await app.camera.emit(Fixtures.sharp(), _at(500));
      await tester.pump();
      expect(find.text('Keep your eyes open and hold still'), findsOneWidget);
      expect(app.camera.pictures, 0);

      await app.camera.emit(Fixtures.sharp(), _at(1600));
      await tester.pump();
      await tester.pump();
      await tester.pump();
      expect(app.camera.pictures, 1);
      expect(app.location, KycRoutes.review);
      expect(app.harness.container.read(kycCaptureControllerProvider).blinkCompletedAt, _at(500));
    });

    testWidgets('no blink within 10 s → clear hint + Try again; shutter stays off; Try again restarts the blink check', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.selfie);
      await tester.pump();
      final cam = app.camera;
      await cam.emit(Fixtures.sharp(), _at(0));
      await cam.emit(Fixtures.sharp(), _at(10001));
      await app.settle(tester);
      expect(find.text("We didn't see a blink. Blink slowly, once."), findsOneWidget);
      expect(find.text('Try again'), findsOneWidget);
      expect(cam.streaming, isFalse, reason: 'analysis paused while waiting for the user');
      expect(find.bySemanticsLabel('Take photo'), findsNothing);
      expect(cam.pictures, 0);

      await tester.tap(find.text('Try again'));
      await app.settle(tester);
      expect(cam.streaming, isTrue);
      expect(find.text('Blink slowly'), findsOneWidget);
      expect(tester.widget<Semantics>(find.bySemanticsLabel('Take photo').first).properties.enabled, isFalse);

      // A blink in the new window is still accepted.
      for (final (ms, eye) in [(20000, 0.9), (20200, 0.1), (20400, 0.9), (21500, 0.9)]) {
        app.faces.next = [FaceSample(leftEyeOpen: eye, rightEyeOpen: eye)];
        await cam.emit(Fixtures.sharp(), _at(ms));
      }
      await app.settle(tester);
      expect(cam.pictures, 1);
      expect(app.location, KycRoutes.review);
    });

    testWidgets('two faces → hint to keep only one face', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.selfie);
      await tester.pump();
      app.faces.next = const [FaceSample(leftEyeOpen: 0.9, rightEyeOpen: 0.9), FaceSample(leftEyeOpen: 0.9, rightEyeOpen: 0.9)];
      await app.camera.emit(Fixtures.sharp(), _at(0));
      await tester.pump();
      expect(find.text('Keep only your face in the oval'), findsOneWidget);
    });
  });

  group('review', () {
    Future<KycTestApp> withPhotos(WidgetTester tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.review);
      final c = app.harness.container.read(kycCaptureControllerProvider.notifier);
      await tester.runAsync(() async {
        await c.accept(KycDocument.idFront, 'cache/a.jpg');
        await c.accept(KycDocument.idBack, 'cache/b.jpg');
        await c.accept(KycDocument.selfie, 'cache/c.jpg', blinkCompletedAt: DateTime.now().toUtc());
      });
      await tester.pump();
      return app;
    }

    testWidgets('three thumbnails; tapping one opens that capture screen in retake mode and returns to review', (tester) async {
      final app = await withPhotos(tester);
      expect(find.byType(Image), findsNWidgets(3));
      await tester.tap(find.bySemanticsLabel('Retake Back of your ID'));
      await tester.pump();
      expect(app.location, '${KycRoutes.idBack}?retake=1');
      await app.settle(tester);
      await tester.tap(find.bySemanticsLabel('Take photo'));
      await app.settle(tester);
      expect(app.location, KycRoutes.review);
    });

    testWidgets('Upload and submit → 202 → token refreshed once → status screen, photos cleared', (tester) async {
      final app = await withPhotos(tester);
      app.identity.kyc = KycStatus.pending;
      await tester.tap(find.text('Upload and submit'));
      await app.settle(tester);
      await app.settle(tester);
      expect(app.uploader.uploads, hasLength(3));
      expect(app.repo.submittedIds, ['rec-1']);
      expect(app.identity.refreshCalls, 1);
      expect(app.harness.state.kycStatus, KycStatus.pending);
      expect(app.location, KycRoutes.status);
      expect(app.harness.container.read(kycCaptureControllerProvider).images, isEmpty);
    });

    testWidgets('upload failure → message, photos kept, still on review', (tester) async {
      final app = await withPhotos(tester);
      app.repo.uploadUrlReplies.add(const Problem.network());
      await tester.tap(find.text('Upload and submit'));
      await app.settle(tester);
      expect(app.location, KycRoutes.review);
      expect(app.harness.container.read(kycCaptureControllerProvider).images, hasLength(3));
      expect(app.identity.refreshCalls, 0);
    });
  });

  group('status', () {
    testWidgets('PENDING copy + badge', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.status);
      await tester.pump();
      expect(find.text("We're checking your ID. This usually takes under a minute."), findsOneWidget);
      expect(find.text('Waiting for review'), findsOneWidget);
      expect(find.text('Emergency SOS'), findsOneWidget);
    });

    for (final (code, text, retry) in [
      (KycRejectionCode.idUnreadable, "We couldn't read your ID number. Use good light and keep the whole card in the frame.", true),
      (KycRejectionCode.faceMismatch, "Your selfie didn't match the photo on your ID. Face the camera in good light and try again.", true),
      (KycRejectionCode.livenessFailed, "We couldn't confirm a live selfie. Blink slowly when asked, and use the front camera.", true),
      (KycRejectionCode.uploadMissing, "Some photos didn't arrive. Please take them again.", true),
      (KycRejectionCode.duplicateIdentity, 'This ID is already linked to another account. Contact the municipality.', false),
    ]) {
      testWidgets('REJECTED ${code.wire} → plain message${retry ? ' + Try again' : ', no Try again'}', (tester) async {
        final app = KycTestApp();
        app.repo.statusReplies.add(KycStatusResult(status: KycStatus.rejected, rejectionCode: code));
        await app.pump(tester, KycRoutes.status);
        await tester.pump();
        expect(find.text(text), findsOneWidget);
        expect(find.text('Try again'), retry ? findsOneWidget : findsNothing);
        if (retry) {
          await tester.tap(find.text('Try again'));
          await tester.pump();
          expect(app.location, KycRoutes.intro);
        }
      });
    }

    testWidgets('VERIFIED → refresh() once → session VERIFIED → home', (tester) async {
      final app = KycTestApp(sessionKyc: KycStatus.pending);
      app.repo.statusReplies.add(const KycStatusResult(status: KycStatus.verified));
      await app.pump(tester, KycRoutes.status);
      app.identity.kyc = KycStatus.verified;
      await app.settle(tester);
      await app.settle(tester);
      expect(app.identity.refreshCalls, 1);
      expect(app.harness.state.kycStatus, KycStatus.verified);
      expect(app.location, '/home');
    });

    testWidgets('Arabic: rejection copy renders right-to-left', (tester) async {
      final app = KycTestApp();
      app.repo.statusReplies.add(const KycStatusResult(status: KycStatus.rejected, rejectionCode: KycRejectionCode.faceMismatch));
      await app.pump(tester, KycRoutes.status, locale: const Locale('ar'));
      await tester.pump();
      expect(find.text('تعذّر التحقق من هويتك'), findsOneWidget);
      expect(Directionality.of(tester.element(find.text('حاول مرة أخرى'))), TextDirection.rtl);
    });
  });
}
