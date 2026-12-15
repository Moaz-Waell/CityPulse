// P7-05 R2 — SOS on the live stack (FR-06, FR-07 app side; QA 5.1 from the phone).
//
//   make android-ports                                   # repo root, stack up
//   adb emu geo fix 31.2357 30.0444                      # a GPS fix (lng lat)
//   bash integration_test/support/grant_permissions.sh emulator-5554 &
//   flutter test integration_test/sos_flow_test.dart -d emulator-5554 --dart-define-from-file=env/local.json
//
// Ali (UNVERIFIED: SOS works before KYC, D6-3) holds the panic button. The
// status screen shows RECEIVED, then he cancels and it shows CANCELLED.
// Prints `panic_to_received_ms` (hold complete → RECEIVED on screen, which
// needs the `201`). Real location: no fake, so the emulator needs a fix.

import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:geolocator/geolocator.dart';
import 'package:integration_test/integration_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/live_stack.dart';

void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('Ali: panic hold → RECEIVED → cancel → CANCELLED', (tester) async {
    // One active alert per citizen: end a leftover first (as the backend e2e).
    await LiveApi().clearActiveAlert(SeedAccounts.ali, SeedAccounts.dina);

    await startApp(tester);
    await signIn(tester, SeedAccounts.ali);

    // UNVERIFIED → onboarding, where the SOS bar is always available.
    await pumpUntil(tester, find.byType(CpSosBar), what: 'the SOS bar on the onboarding screen');
    await _expectLocation(tester);

    await tester.tap(find.byType(CpSosBar).first);
    await pumpUntil(tester, find.byKey(const ValueKey('sos-panic')), what: 'the panic button');
    await _wait(tester, const Duration(seconds: 2)); // the screen's GPS warm-up

    // Hold 1 s (CpMotion.holdToSend); the SOS goes out when the ring is full.
    final gesture = await tester.startGesture(tester.getCenter(find.byKey(const ValueKey('sos-panic'))));
    await _wait(tester, CpMotion.holdToSend);
    final watch = Stopwatch()..start();
    await _wait(tester, const Duration(milliseconds: 150));
    await gesture.up();

    await pumpUntil(
      tester,
      find.byKey(const ValueKey('sos-status-badge-RECEIVED')),
      what: 'RECEIVED on the status screen',
      timeout: const Duration(seconds: 15),
    );
    watch.stop();
    expect(find.byKey(const ValueKey('direct-dial-panel')), findsNothing, reason: 'the SOS was sent, no fallback');
    reportTiming('sos', 'panic_to_received_ms', watch.elapsedMilliseconds, 'ms');
    await _wait(tester, const Duration(seconds: 1));

    // Cancel → confirm → CANCELLED.
    await tester.ensureVisible(find.byKey(const ValueKey('sos-cancel')));
    await tester.tap(find.byKey(const ValueKey('sos-cancel')));
    await pumpUntil(tester, find.byKey(const Key('sos-cancel-confirm')), what: 'the cancel dialog');
    await tester.tap(find.byKey(const Key('sos-cancel-confirm')));
    await pumpUntil(tester, find.byKey(const ValueKey('sos-status-badge-CANCELLED')), what: 'CANCELLED on the status screen');
    await screenshot(binding, tester, 'r2-sos-cancelled');
  });
}

/// The panic flow needs the OS permission (granted by the helper script) and
/// a fix from the emulator (`adb emu geo fix`). Fails clearly otherwise.
Future<void> _expectLocation(WidgetTester tester) async {
  final end = DateTime.now().add(const Duration(seconds: 30));
  var permission = await Geolocator.checkPermission();
  while (permission != LocationPermission.always && permission != LocationPermission.whileInUse) {
    if (DateTime.now().isAfter(end)) {
      fail('location permission not granted: start `bash integration_test/support/grant_permissions.sh emulator-5554 &` before the test');
    }
    await _wait(tester, const Duration(milliseconds: 500));
    permission = await Geolocator.checkPermission();
  }
  try {
    await Geolocator.getCurrentPosition(locationSettings: const LocationSettings(timeLimit: Duration(seconds: 15)));
  } on Object catch (e) {
    fail('no GPS fix within 15 s (${e.runtimeType}): run `adb emu geo fix 31.2357 30.0444` and retry');
  }
}

Future<void> _wait(WidgetTester tester, Duration d) async {
  final end = DateTime.now().add(d);
  while (DateTime.now().isBefore(end)) {
    await tester.pump(const Duration(milliseconds: 50));
  }
}
