import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:flutter_foreground_task/flutter_foreground_task.dart';
import 'package:geolocator/geolocator.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'foreground_tracking.g.dart';

/// The `flutter_foreground_task` calls [ForegroundTracking] needs (tests fake it).
abstract interface class ForegroundServicePlatform {
  Future<bool> isRunning();

  Future<bool> start({required String title, required String text});

  Future<bool> update({required String title, required String text});

  Future<bool> stop();

  /// Android 13+ `POST_NOTIFICATIONS`; `true` when granted.
  Future<bool> requestNotificationPermission();

  /// Location runtime permission (while-in-use or always) is granted.
  /// Android 14 refuses a `location` foreground service without it.
  Future<bool> locationGranted();
}

/// Keeps the app process alive while an SOS is active (P4-05 R4, §19.11):
/// an Android foreground service of type `location` with the notification
/// "Sharing your location with the dispatcher".
///
/// **The service does not run any Dart code.** GPS (`geolocator`) and the
/// tracking WebSocket stay in the main isolate, which keeps running while
/// the service holds the process (the WebRTC call needs the same socket and
/// isolate). The service stops with the task: swiping the app away from
/// recents ends tracking (`stopWithTask`).
///
/// Only while-in-use location is needed: Android lets a `location`
/// foreground service started while the app is visible keep reading the
/// location in the background, so `ACCESS_BACKGROUND_LOCATION` is never asked.
///
/// Every call is best effort: a failure is logged and never thrown, so the
/// SOS never waits on it.
class ForegroundTracking {
  new([ForegroundServicePlatform? platform]) : _platform = platform ?? FlutterForegroundServicePlatform();

  final ForegroundServicePlatform _platform;

  /// The notification on screen now, to post it again after a late grant.
  ({String title, String text})? _shown;

  /// Starts (or updates) the service. Skipped when location is not granted.
  Future<bool> start({required String title, required String text}) async {
    try {
      if (!await _platform.locationGranted()) {
        AppLog.info('tracking service: not started (no location permission)');
        return false;
      }
      _shown = (title: title, text: text);
      if (await _platform.isRunning()) return await _platform.update(title: title, text: text);
      final ok = await _platform.start(title: title, text: text);
      AppLog.info('tracking service: ${ok ? 'started' : 'refused by the system'}');
      return ok;
    } on Object catch (e) {
      AppLog.warn('tracking service: start failed (${e.runtimeType})');
      return false;
    }
  }

  Future<void> update({required String title, required String text}) async {
    try {
      _shown = (title: title, text: text);
      if (await _platform.isRunning()) await _platform.update(title: title, text: text);
    } on Object catch (e) {
      AppLog.warn('tracking service: update failed (${e.runtimeType})');
    }
  }

  Future<void> stop() async {
    _shown = null;
    try {
      if (await _platform.isRunning()) {
        await _platform.stop();
        AppLog.info('tracking service: stopped');
      }
    } on Object catch (e) {
      AppLog.warn('tracking service: stop failed (${e.runtimeType})');
    }
  }

  /// Asked after the SOS has gone out; callers never await it before sending.
  ///
  /// The service started before the answer, and Android drops a notification
  /// posted while `POST_NOTIFICATIONS` was denied, so a grant posts it again.
  Future<void> requestNotificationPermission() async {
    try {
      final granted = await _platform.requestNotificationPermission();
      final shown = _shown;
      if (granted && shown != null) await update(title: shown.title, text: shown.text);
    } on Object catch (e) {
      AppLog.warn('tracking service: notification permission failed (${e.runtimeType})');
    }
  }
}

/// [ForegroundServicePlatform] over `flutter_foreground_task` 11.
class FlutterForegroundServicePlatform implements ForegroundServicePlatform {
  static const _serviceId = 4205;
  static bool _initialized = false;

  void _init() {
    if (_initialized) return;
    _initialized = true;
    FlutterForegroundTask.init(
      androidNotificationOptions: AndroidNotificationOptions(
        channelId: 'citypulse_sos_tracking',
        channelName: 'SOS location sharing',
        channelDescription: 'Shown while your location is shared with the dispatcher.',
        onlyAlertOnce: true,
      ),
      iosNotificationOptions: const IOSNotificationOptions(showNotification: false),
      foregroundTaskOptions: taskOptions,
    );
  }

  /// `stopWithTask` stays unset on purpose: in 11.0.3 `true` stops the service
  /// as soon as no activity is resumed (dialer, home), and Android then
  /// freezes the process. Unset, the manifest's `android:stopWithTask="true"`
  /// applies: only removing the task (swipe from recents) stops it.
  @visibleForTesting
  static ForegroundTaskOptions get taskOptions =>
      ForegroundTaskOptions(eventAction: ForegroundTaskEventAction.nothing(), allowAutoRestart: false);

  @override
  Future<bool> isRunning() => FlutterForegroundTask.isRunningService;

  @override
  Future<bool> start({required String title, required String text}) async {
    _init();
    final result = await FlutterForegroundTask.startService(
      serviceId: _serviceId,
      serviceTypes: const [ForegroundServiceTypes.location],
      notificationTitle: title,
      notificationText: text,
    );
    return result is ServiceRequestSuccess;
  }

  @override
  Future<bool> update({required String title, required String text}) async =>
      await FlutterForegroundTask.updateService(notificationTitle: title, notificationText: text) is ServiceRequestSuccess;

  @override
  Future<bool> stop() async => await FlutterForegroundTask.stopService() is ServiceRequestSuccess;

  @override
  Future<bool> requestNotificationPermission() async {
    if (await FlutterForegroundTask.checkNotificationPermission() == NotificationPermission.granted) return true;
    return await FlutterForegroundTask.requestNotificationPermission() == NotificationPermission.granted;
  }

  @override
  Future<bool> locationGranted() async {
    final p = await Geolocator.checkPermission();
    return p == LocationPermission.whileInUse || p == LocationPermission.always;
  }
}

@Riverpod(keepAlive: true)
ForegroundTracking foregroundTracking(Ref ref) => ForegroundTracking();
