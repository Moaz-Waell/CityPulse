import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/media/report_camera.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../features/onboarding/kyc/kyc_fakes.dart';

void main() {
  late List<FakeCaptureCamera> cams;
  late List<String> events;
  late ProviderContainer container;

  setUp(() {
    cams = [];
    events = [];
    container = ProviderContainer(
      overrides: [
        captureCameraFactoryProvider.overrideWithValue((facing) {
          final c = FakeCaptureCamera(facing, events: events);
          cams.add(c);
          return c;
        }),
      ],
    );
    addTearDown(container.dispose);
  });

  ReportCamera camera() => container.read(reportCameraProvider.notifier);
  ReportCameraState state() => container.read(reportCameraProvider);

  testWidgets('one controller for three photos; released after the lease goes', (tester) async {
    final lease = camera().acquire();
    await tester.pump();
    expect(state().status, ReportCameraStatus.ready);
    final paths = [for (var i = 0; i < 3; i++) await camera().takePicture(lease)];
    expect(paths, ['cache/CAP1.jpg', 'cache/CAP2.jpg', 'cache/CAP3.jpg']);
    expect(cams, hasLength(1));

    camera().release(lease);
    await tester.pump();
    await tester.pump();
    expect(cams.single.disposed, isTrue);
    expect(state().status, ReportCameraStatus.closed);
  });

  testWidgets('a lease that is not the newest cannot take pictures', (tester) async {
    final old = camera().acquire();
    final current = camera().acquire();
    await tester.pump();
    await expectLater(camera().takePicture(old), throwsA(isA<CameraUnavailable>()));
    expect(await camera().takePicture(current), 'cache/CAP1.jpg');
    expect(cams, hasLength(1), reason: 'the second screen takes over the open camera');
  });

  testWidgets('lifecycle: released on inactive, reopened on resumed', (tester) async {
    camera().acquire();
    await tester.pump();
    camera().didChangeAppLifecycleState(AppLifecycleState.inactive);
    await tester.pump();
    expect(cams.first.disposed, isTrue);
    camera().didChangeAppLifecycleState(AppLifecycleState.resumed);
    await tester.pump();
    expect(cams, hasLength(2));
    expect(state().status, ReportCameraStatus.ready);
    expect(events, ['init back', 'disposed back', 'init back'], reason: 'old dispose awaited before the new open');
  });

  testWidgets('open failure → failed (the step shows "Try again"); retry opens a new one', (tester) async {
    container.dispose();
    var first = true;
    container = ProviderContainer(
      overrides: [
        captureCameraFactoryProvider.overrideWithValue((facing) {
          final c = FakeCaptureCamera(facing, events: events);
          if (first) c.initError = const CameraUnavailable(denied: true);
          first = false;
          cams.add(c);
          return c;
        }),
      ],
    );
    camera().acquire();
    await tester.pump();
    expect(state().status, ReportCameraStatus.failed);
    expect(state().error?.denied, isTrue);
    await camera().retry();
    await tester.pump();
    expect(state().status, ReportCameraStatus.ready);
  });
}
