import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_address_pin_picker.dart';
import 'package:citypulse_mobile/features/onboarding/address/presentation/screens/address_screen.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/fake_http.dart';
import '../../../helpers/fake_onboarding_api.dart';
import '../onboarding_test_app.dart';

void main() {
  late FakeOnboardingApi api;
  ValueChanged<PinLatLng>? idle;

  Widget fakeMap(BuildContext context, PinLatLng initial, ValueChanged<PinMapController> onReady, ValueChanged<PinLatLng> onIdle) {
    idle = onIdle;
    return const SizedBox.expand();
  }

  List<RouteBase> routes() => [
    GoRoute(
      path: Routes.onboarding,
      builder: (context, state) => const Scaffold(body: Text(hubLabel)),
      routes: [
        GoRoute(
          path: child(Routes.onboardingAddress),
          builder: (context, state) => AddressScreen(mapBuilder: fakeMap),
        ),
      ],
    ),
  ];

  setUp(() => api = FakeOnboardingApi());

  Future<void> cameraIdle(WidgetTester tester, PinLatLng p) async {
    idle!(p);
    await tester.pump(const Duration(milliseconds: 600));
    await settle(tester);
  }

  Future<void> tapSave(WidgetTester tester) async {
    final form = find.descendant(of: find.byType(ListView), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('address.save')), 200, scrollable: form);
    await tester.tap(find.byKey(const Key('address.save')));
    await settle(tester);
  }

  testWidgets('lookup fills governorate / district / street; save → PUT body → back to the hub', (tester) async {
    await pumpOnboarding(tester, api: api, routes: routes(), initial: Routes.onboardingAddress);
    // No location in tests → Cairo centre + "Use my location".
    expect(find.byKey(const Key('pin.useMyLocation')), findsOneWidget);

    await cameraIdle(tester, (lat: 30.0444, lng: 31.2357));
    expect(api.lookupCalls, 1);
    expect(find.text('Talaat Harb, Downtown, Cairo'), findsOneWidget);
    expect(tester.widget<TextField>(find.byKey(const Key('address.street'))).controller!.text, 'Talaat Harb');

    await tester.enterText(find.byKey(const Key('address.building')), '12');
    await tapSave(tester);

    expect(api.paths.last, '/api/identity/me/address');
    expect(api.bodies.last, {
      'home': {'lat': 30.0444, 'lng': 31.2357},
      'governorate': 'Cairo',
      'district': 'Downtown',
      'street': 'Talaat Harb',
      'building': '12',
      'floor': null,
      'apartment': null,
    });
    await tester.pumpAndSettle();
    expect(find.text(hubLabel), findsOneWidget);
  });

  testWidgets('503 GEOCODING_UNAVAILABLE → manual chip; empty fields are required, nothing sent', (tester) async {
    api.lookupReply = FakeReply.problem(503, 'GEOCODING_UNAVAILABLE', retryable: true, headers: {'Retry-After': '30'});
    await pumpOnboarding(tester, api: api, routes: routes(), initial: Routes.onboardingAddress);
    await cameraIdle(tester, (lat: 30.0444, lng: 31.2357));
    expect(find.text("Couldn't find the address — type it in"), findsOneWidget);

    await tapSave(tester);
    expect(find.text('Required'), findsNWidgets(4));
    expect(api.paths.where((p) => p == '/api/identity/me/address'), isEmpty);

    await tester.enterText(find.byKey(const Key('address.governorate')), 'Giza');
    await tester.enterText(find.byKey(const Key('address.district')), 'Dokki');
    await tester.enterText(find.byKey(const Key('address.street')), 'Tahrir St');
    await tester.enterText(find.byKey(const Key('address.building')), '5');
    await tester.enterText(find.byKey(const Key('address.apartment')), '  ');
    await tapSave(tester);
    expect(api.bodies.last['governorate'], 'Giza');
    expect(api.bodies.last['apartment'], isNull);
  });
}
