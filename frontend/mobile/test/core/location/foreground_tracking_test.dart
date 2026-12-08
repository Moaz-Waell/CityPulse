import 'package:citypulse_mobile/core/location/foreground_tracking.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../features/sos/sos_harness.dart';

class _Throwing extends FakeForegroundPlatform {
  @override
  Future<bool> start({required String title, required String text}) => throw StateError('ForegroundServiceStartNotAllowedException');
}

void main() {
  test('starts once (type location), then updates the text', () async {
    final p = FakeForegroundPlatform();
    final t = ForegroundTracking(p);
    expect(await t.start(title: 'SOS active', text: 'Sending your SOS…'), isTrue);
    await t.start(title: 'SOS active', text: 'Sharing your location with the dispatcher');
    expect(p.calls, ['start', 'update']);
  });

  test('no location permission → not started, never asks', () async {
    final p = FakeForegroundPlatform()..location = false;
    expect(await ForegroundTracking(p).start(title: 't', text: 'x'), isFalse);
    expect(p.calls, isEmpty);
  });

  test('a refused start (e.g. from the background) is logged, never thrown', () async {
    expect(await ForegroundTracking(_Throwing()).start(title: 't', text: 'x'), isFalse);
  });

  test('notification permission granted while the service runs → the notification is posted again', () async {
    // Android drops a foreground-service notification posted before POST_NOTIFICATIONS was granted.
    final p = FakeForegroundPlatform();
    final t = ForegroundTracking(p);
    await t.start(title: 'SOS active', text: 'Sharing your location with the dispatcher');
    final asked = t.requestNotificationPermission();
    p.notificationAnswer.complete(true);
    await asked;
    expect(p.calls, ['start', 'notification', 'update']);
    expect(p.lastText, 'Sharing your location with the dispatcher');
  });

  test('notification permission refused → nothing posted again', () async {
    final p = FakeForegroundPlatform();
    final t = ForegroundTracking(p);
    await t.start(title: 'SOS active', text: 'x');
    final asked = t.requestNotificationPermission();
    p.notificationAnswer.complete(false);
    await asked;
    expect(p.calls, ['start', 'notification']);
  });

  test('the service survives the app going to the background (dialer, home); only a task swipe ends it', () {
    // flutter_foreground_task 11: stopWithTask: true stops the service when no activity is resumed
    // (TrackVisibilityUtils), so the dialer froze the SOS retries. Unset → the manifest's
    // android:stopWithTask="true" applies: Android stops it only when the task is removed.
    final options = FlutterForegroundServicePlatform.taskOptions;
    expect(options.stopWithTask, isNull);
    expect(options.allowAutoRestart, isFalse);
  });

  test('stop only when running', () async {
    final p = FakeForegroundPlatform();
    final t = ForegroundTracking(p);
    await t.stop();
    expect(p.calls, isEmpty);
    await t.start(title: 't', text: 'x');
    await t.stop();
    expect(p.calls, ['start', 'stop']);
  });
}
