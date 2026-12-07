import 'dart:async';

import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/blink_detector.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_camera_controller.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_routes.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/screens/kyc_selfie_screen.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../kyc_fakes.dart';
import '../kyc_test_app.dart';

final _t0 = DateTime.utc(2026, 12, 7, 12);
DateTime _at(int ms) => _t0.add(Duration(milliseconds: ms));

/// Steady, bright, sharp frames for [ms] → auto-capture on an ID screen.
Future<void> _steadyFrames(WidgetTester tester, FakeCaptureCamera cam, {int start = 0, int ms = 700}) async {
  for (var t = start; t <= start + ms; t += 100) {
    await cam.emit(Fixtures.sharp(), _at(t));
    await tester.pump();
  }
}

/// [total] of fake time with a live preview (raw frames every 500 ms, so the
/// no-frames watchdog stays quiet) and one analysed frame per tick.
Future<void> _liveFor(WidgetTester tester, FakeCaptureCamera cam, Duration total, {int fromMs = 0}) async {
  const step = Duration(milliseconds: 500);
  for (var t = Duration.zero; t < total; t += step) {
    await cam.emit(Fixtures.sharp(), _at(fromMs + t.inMilliseconds));
    await tester.pump(step);
  }
}

const _blinkTimeout = "We didn't see a blink. Blink slowly, once.";

void main() {
  group('camera handover (live-check bug #6)', () {
    testWidgets('ID front and ID back share one back camera; the back screen gets the frames', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.idFront);
      await tester.pump();
      final back = app.camera;
      await _steadyFrames(tester, back);
      await app.settle(tester);
      expect(app.location, KycRoutes.idBack);

      expect(app.cameras, hasLength(1), reason: 'no second controller for ID back');
      expect(back.disposed, isFalse);
      expect(back.streaming, isTrue, reason: 'the back screen took over the stream');

      await _steadyFrames(tester, back, start: 5000);
      await app.settle(tester);
      expect(back.pictures, 2);
      expect(app.location, KycRoutes.selfie);
    });

    testWidgets('ID back → selfie: the back camera is fully released before the front one opens', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.idBack);
      await tester.pump();
      final back = app.camera..disposeGate = Completer<void>();

      await _steadyFrames(tester, back);
      await app.settle(tester);
      expect(app.location, KycRoutes.selfie);
      expect(app.cameraEvents, ['init back'], reason: 'front waits while the back release is still running');

      back.disposeGate!.complete();
      await app.settle(tester);
      expect(app.cameraEvents, ['init back', 'disposed back', 'init front']);
      expect(app.camera.facing, CameraFacing.front);
      expect(app.camera.streaming, isTrue);
      expect(back.disposeCalls, 1, reason: 'released exactly once');
    });

    testWidgets('no preview frames for 3 s → "camera not available" + Try again, which opens it again', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.idFront);
      await tester.pump();
      final first = app.camera;
      expect(first.streaming, isTrue);

      await tester.pump(KycCamera.noFramesLimit + const Duration(milliseconds: 100));
      await app.settle(tester);
      expect(find.text('The camera is not available.'), findsOneWidget);
      expect(first.disposed, isTrue);

      await tester.tap(find.text('Try again'));
      await app.settle(tester);
      expect(app.cameras, hasLength(2));
      expect(app.camera.streaming, isTrue);
      expect(find.text('The camera is not available.'), findsNothing);
    });

    testWidgets('frames keep the watchdog quiet', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.idFront);
      await tester.pump();
      for (var i = 0; i < 10; i++) {
        app.camera.tick();
        await tester.pump(const Duration(seconds: 1));
      }
      expect(find.text('The camera is not available.'), findsNothing);
      expect(app.cameras, hasLength(1));
    });

    testWidgets('app inactive → camera released; resumed → reopened and frames restart', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.idFront);
      await tester.pump();
      final first = app.camera;

      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      await app.settle(tester);
      expect(first.disposed, isTrue);

      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await app.settle(tester);
      expect(app.cameras, hasLength(2));
      expect(app.camera.streaming, isTrue);
    });

    testWidgets('leaving the flow (×) releases the camera', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.idFront);
      await tester.pump();
      final cam = app.camera;
      await tester.tap(find.byTooltip('Close'));
      await app.settle(tester);
      expect(app.location, '/onboarding');
      // The page leaves after its pop transition; the camera closes after that frame.
      await tester.pump(const Duration(seconds: 1));
      await app.settle(tester);
      expect(cam.disposed, isTrue);
    });
  });

  group('selfie blink window (live-check bug #7)', () {
    testWidgets(
      'every analysis throws → after 10 s on its own clock: "We didn\'t see a blink" + Try again; Try again starts a new window',
      (tester) async {
        final app = KycTestApp();
        await app.pump(tester, KycRoutes.selfie);
        await tester.pump();
        final cam = app.camera;
        app.faces.error = StateError('rejected frame');

        // 9.5 s: fewer than 30 failures, window still open.
        await _liveFor(tester, cam, const Duration(milliseconds: 9500));
        expect(find.text(_blinkTimeout), findsNothing);
        await _liveFor(tester, cam, const Duration(seconds: 1), fromMs: 9500);
        await app.settle(tester);
        expect(find.text(_blinkTimeout), findsOneWidget);
        expect(find.text('Try again'), findsOneWidget);
        expect(cam.streaming, isFalse);

        // Try again: a fresh 10 s window, and a working analysis captures after a blink.
        app.faces.error = null;
        await tester.tap(find.text('Try again'));
        await app.settle(tester);
        expect(cam.streaming, isTrue);
        expect(find.text(_blinkTimeout), findsNothing);
        for (var i = 0; i < 9; i++) {
          cam.tick(); // preview alive, nothing analysed
          await tester.pump(const Duration(seconds: 1));
        }
        expect(find.text(_blinkTimeout), findsNothing, reason: 'the clock was reset');
        for (final (ms, eye) in [(30000, 0.9), (30200, 0.1), (30400, 0.9), (31500, 0.9)]) {
          app.faces.next = [FaceSample(leftEyeOpen: eye, rightEyeOpen: eye)];
          await cam.emit(Fixtures.sharp(), _at(ms));
        }
        await app.settle(tester);
        expect(cam.pictures, 1);
        expect(app.location, KycRoutes.review);
      },
    );

    testWidgets('more than 30 failed analyses in a row → the same panel at once', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.selfie);
      await tester.pump();
      final cam = app.camera;
      app.faces.error = StateError('rejected frame');
      for (var i = 0; i <= kycMaxAnalysisFailures; i++) {
        await cam.emit(Fixtures.sharp(), _at(i * 80));
      }
      await app.settle(tester);
      expect(find.text(_blinkTimeout), findsOneWidget);
      expect(app.faces.analyses, kycMaxAnalysisFailures + 1);
      expect(cam.streaming, isFalse);
    });

    testWidgets('a blink seen near the end of the window is not cut off while the eyes settle', (tester) async {
      final app = KycTestApp();
      await app.pump(tester, KycRoutes.selfie);
      await tester.pump();
      final cam = app.camera;
      await _liveFor(tester, cam, const Duration(milliseconds: 9000));
      app.faces.next = const [FaceSample(leftEyeOpen: 0.1, rightEyeOpen: 0.1)];
      await cam.emit(Fixtures.sharp(), _at(9100));
      app.faces.next = const [FaceSample(leftEyeOpen: 0.9, rightEyeOpen: 0.9)];
      await cam.emit(Fixtures.sharp(), _at(9300));
      await tester.pump(const Duration(seconds: 1)); // past the 10 s mark
      expect(find.text(_blinkTimeout), findsNothing);
      await cam.emit(Fixtures.sharp(), _at(10400));
      await app.settle(tester);
      expect(cam.pictures, 1);
      expect(app.location, KycRoutes.review);
    });

    testWidgets('one face analyzer for the whole selfie screen, never closed while frames stream', (tester) async {
      final app = KycTestApp()..countAnalyzers = true;
      await app.pump(tester, KycRoutes.selfie);
      await tester.pump();
      final cam = app.camera;
      for (var i = 0; i < 5; i++) {
        await cam.emit(Fixtures.sharp(), _at(i * 100));
        await tester.pump();
      }
      expect(app.analyzersBuilt, hasLength(1));
      final analyzer = app.analyzersBuilt.single;
      expect(analyzer.closed, isFalse);
      expect(analyzer.analyses, 5);
      expect(find.text('Blink slowly'), findsOneWidget);
    });
  });
}
