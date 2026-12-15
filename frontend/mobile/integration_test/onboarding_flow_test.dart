// P7-05 R3 — onboarding on in-process fakes (FR-01, FR-02 app side). No
// backend, no live OTP: the stack does not need to be up.
//
//   flutter test integration_test/onboarding_flow_test.dart -d emulator-5554 --dart-define-from-file=env/local.json
//
// The real app runs on the emulator with the repository fakes from `test/`
// behind existing provider seams: phone → OTP → name + password → address pin
// (fake geocoder) → ID front → ID back → blink selfie (fake camera frames,
// fake face analysis) → submitted → PENDING → VERIFIED (fake) → home.
// Only the address map is real (MapLibre + OpenFreeMap tiles).

import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/core/location/location_service.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/blink_detector.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/controllers/kyc_status_controller.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:material_ui/material_ui.dart';

import '../test/features/onboarding/kyc/kyc_fakes.dart';
import '../test/features/onboarding/kyc/kyc_test_app.dart';
import '../test/helpers/fake_http.dart';
import '../test/helpers/fake_onboarding_api.dart';
import '../test/helpers/fake_session.dart' show testBaseUrl;
import 'support/live_stack.dart';

void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('new citizen: phone → OTP → details → address → ID front/back → blink selfie → VERIFIED home', (tester) async {
    // KYC fakes (repository, uploader, temp store, face analyzer, still
    // decoder, compressor, camera factory) exactly as the widget tests use them.
    final kyc = KycTestApp()..pollTiming = KycPollTiming(delay: (_) => Future<void>.delayed(const Duration(milliseconds: 500)));
    final identity = kyc.identity..kyc = KycStatus.unverified;
    // A new citizen: the KYC intro's status check answers UNVERIFIED; later
    // polls answer PENDING (the fake's default) until the test adds VERIFIED.
    kyc.repo.statusReplies.add(const KycStatusResult(status: KycStatus.unverified));
    final api = _ServerLikeOnboardingApi();
    final home = GeoPoint(lat: 30.0444, lng: 31.2357, accuracyM: 5, capturedAt: DateTime.now().toUtc());

    await startApp(
      tester,
      overrides: [
        ...kyc.overrides,
        authDioProvider.overrideWithValue(Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(identity.handle)),
        apiClientProvider.overrideWithValue(
          ApiClient(Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(api.handle)),
        ),
        locationServiceProvider.overrideWithValue(FixedLocationService(home)),
      ],
    );

    // 1. Phone → code.
    await pumpUntil(tester, find.byKey(const Key('login.signup')), what: 'the login screen');
    await tester.tap(find.byKey(const Key('login.signup')));
    await pumpUntil(tester, find.byKey(const Key('flow.phone')), what: 'the sign-up phone step');
    await tester.enterText(find.byKey(const Key('flow.phone')), '01012345678');
    await tester.tap(find.byKey(const Key('flow.sendCode')));

    // 2. OTP (the R5 resend time is shown while the countdown runs).
    await pumpUntil(tester, find.byKey(const Key('otp.input')), what: 'the OTP step');
    expect(find.byKey(const Key('otp.resendAt')), findsOneWidget);
    await tester.enterText(find.byKey(const Key('otp.input')), '123456');

    // 3. Name + password → account created (UNVERIFIED) → onboarding hub.
    await pumpUntil(tester, find.byKey(const Key('signup.name')), what: 'the details step');
    await tester.enterText(find.byKey(const Key('signup.name')), 'Nour Citizen');
    await tester.enterText(find.byKey(const Key('flow.password')), 'Onboard-test-2026');
    await tester.ensureVisible(find.byKey(const Key('signup.submit')));
    await tester.tap(find.byKey(const Key('signup.submit')));
    await pumpUntil(tester, find.byKey(const Key('hub.next')), what: 'the onboarding hub');
    expect(api.paths, containsAllInOrder(['/api/identity/otp/request', '/api/identity/signup']));

    // 4. Address: the pin starts at the fix, the fake geocoder fills the
    // fields. The form is a lazy list under the map: scroll to each field.
    await _tapHubNext(tester);
    await pumpUntil(tester, find.byKey(const Key('pin.centre')), what: 'the address screen');
    final form = find.descendant(of: find.byType(ListView), matching: find.byType(Scrollable)).first;
    Future<void> scrollTo(String key) async {
      await tester.scrollUntilVisible(find.byKey(Key(key)), 200, scrollable: form);
      await tester.pump();
    }

    await scrollTo('address.street');
    await pumpUntil(tester, find.text('Talaat Harb'), what: 'the street from the fake geocoder', timeout: const Duration(seconds: 30));
    await scrollTo('address.building');
    await tester.enterText(find.byKey(const Key('address.building')), '12');
    await scrollTo('address.save');
    await tester.tap(find.byKey(const Key('address.save')));
    await pumpUntil(tester, find.byKey(const Key('hub.step.address.done')), what: 'address done on the hub');

    // 5. KYC intro → ID front → ID back (manual shutter on the fake camera).
    await _tapHubNext(tester);
    await pumpUntil(tester, find.text('Start'), what: 'the KYC intro');
    await tester.tap(find.text('Start'));
    for (final side in ['Front of your ID', 'Back of your ID']) {
      await pumpUntil(tester, find.text(side), what: side);
      await pumpUntil(tester, find.bySemanticsLabel('Take photo'), what: 'the shutter');
      await _settle(tester, const Duration(milliseconds: 500));
      await tester.tap(find.bySemanticsLabel('Take photo').first);
    }

    // 6. Blink selfie: open → closed → open, then 1 s steady → still taken.
    await pumpUntil(tester, find.text('Blink slowly'), what: 'the selfie step');
    final cam = kyc.camera;
    final t0 = DateTime.now().toUtc();
    DateTime at(int ms) => t0.add(Duration(milliseconds: ms));
    for (final (ms, eyes) in [(100, 0.9), (300, 0.1), (500, 0.9), (1600, 0.9)]) {
      kyc.faces.next = [FaceSample(leftEyeOpen: eyes, rightEyeOpen: eyes)];
      await cam.emit(Fixtures.sharp(), at(ms));
      await tester.pump();
    }

    // 7. Review → submit → PENDING, then the fake verdict VERIFIED → home.
    await pumpUntil(tester, find.text('Upload and submit'), what: 'the review screen');
    identity.kyc = KycStatus.pending;
    await tester.ensureVisible(find.text('Upload and submit'));
    await tester.tap(find.text('Upload and submit'));
    await pumpUntil(tester, find.text('Waiting for review'), what: 'the PENDING status');
    expect(kyc.uploader.uploads, hasLength(3));
    expect(kyc.repo.submittedIds, hasLength(1));

    identity.kyc = KycStatus.verified;
    kyc.repo.statusReplies.add(const KycStatusResult(status: KycStatus.verified));
    await pumpUntil(tester, find.byKey(const Key('home.report')), what: 'the VERIFIED citizen home', timeout: const Duration(seconds: 30));
    await screenshot(binding, tester, 'r3-verified-home');
  });
}

/// The hub keeps `hub.next` disabled (and shows a progress bar) while it
/// loads the profile (`GET /me`); a tap before that lands on a disabled
/// button and does nothing (onboarding run 20261215T124558Z). Wait until the
/// button is enabled and the bar is gone, then tap.
Future<void> _tapHubNext(WidgetTester tester) async {
  final next = find.byKey(const Key('hub.next'));
  final end = DateTime.now().add(const Duration(seconds: 20));
  while (true) {
    await tester.pump(const Duration(milliseconds: 50));
    final ready =
        next.evaluate().isNotEmpty &&
        tester.widget<CpButton>(next).onPressed != null &&
        find.byType(LinearProgressIndicator).evaluate().isEmpty;
    if (ready) break;
    if (DateTime.now().isAfter(end)) fail('hub.next did not become enabled within 20 s');
  }
  await tester.tap(next);
}

Future<void> _settle(WidgetTester tester, Duration d) async {
  final end = DateTime.now().add(d);
  while (DateTime.now().isBefore(end)) {
    await tester.pump(const Duration(milliseconds: 50));
  }
}

/// The shared fake answers `GET /me` with `address: null` every time; the
/// real server returns what `PUT /me/address` saved, and the hub reads that.
class _ServerLikeOnboardingApi extends FakeOnboardingApi {
  Object? _saved;

  @override
  FakeReply handle(RequestOptions r) {
    if (r.path == '/api/identity/me/address') _saved = r.data;
    if (r.path == '/api/identity/me' && _saved != null && meReply == null) {
      paths.add(r.path);
      return FakeReply.json(200, {
        'id': '9d1a0000-0000-4000-8000-000000000001',
        'full_name': 'Nour Citizen',
        'role': 'CITIZEN',
        'kyc_status': 'UNVERIFIED',
        'address': _saved,
      });
    }
    return super.handle(r);
  }
}
