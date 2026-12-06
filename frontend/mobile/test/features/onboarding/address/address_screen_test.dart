import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_address_pin_picker.dart';
import 'package:citypulse_mobile/core/location/location_service.dart';
import 'package:citypulse_mobile/features/onboarding/address/presentation/screens/address_screen.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:geolocator/geolocator.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/fake_http.dart';
import '../../../helpers/fake_onboarding_api.dart';
import '../onboarding_test_app.dart';

/// Fake geolocator (extends the platform class so the token check passes).
class FakeGeo extends GeolocatorPlatform {
  bool serviceEnabled = false;
  LocationPermission permission = LocationPermission.denied;
  LocationPermission afterRequest = LocationPermission.whileInUse;
  Position? fix;
  int requests = 0;
  int appSettingsOpened = 0;

  @override
  Future<bool> isLocationServiceEnabled() async => serviceEnabled;

  @override
  Future<LocationPermission> checkPermission() async => permission;

  @override
  Future<LocationPermission> requestPermission() async {
    requests++;
    return permission = afterRequest;
  }

  @override
  Future<Position> getCurrentPosition({LocationSettings? locationSettings}) async =>
      fix ?? (throw const LocationServiceDisabledException());

  @override
  Future<bool> openAppSettings() async {
    appSettingsOpened++;
    return true;
  }

  @override
  Future<bool> openLocationSettings() async => true;
}

Position position(double lat, double lng, {bool mocked = false}) => Position(
  latitude: lat,
  longitude: lng,
  timestamp: DateTime.utc(2026, 12, 6, 10),
  accuracy: 8,
  altitude: 0,
  altitudeAccuracy: 0,
  heading: 0,
  headingAccuracy: 0,
  speed: 0,
  speedAccuracy: 0,
  isMocked: mocked,
);

/// [PinMapController] without a platform view: a move reports camera idle.
class FakeMap implements PinMapController {
  ValueChanged<PinLatLng>? onIdle;
  final List<PinLatLng> moves = [];

  @override
  Future<void> moveTo(PinLatLng point) async {
    moves.add(point);
    onIdle?.call(point);
  }
}

void main() {
  late FakeOnboardingApi api;
  late FakeGeo geo;
  late FakeMap map;
  ValueChanged<PinLatLng>? idle;

  Widget fakeMap(BuildContext context, PinLatLng initial, ValueChanged<PinMapController> onReady, ValueChanged<PinLatLng> onIdle) {
    idle = onIdle;
    map.onIdle = onIdle;
    onReady(map);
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

  Future<void> pump(WidgetTester tester) => pumpOnboarding(
    tester,
    api: api,
    routes: routes(),
    initial: Routes.onboardingAddress,
    overrides: [locationServiceProvider.overrideWithValue(LocationService(platform: geo, targetPlatform: TargetPlatform.android))],
  );

  setUp(() {
    api = FakeOnboardingApi();
    geo = FakeGeo(); // GPS off: no dialog on open, Cairo + "Use my location"
    map = FakeMap();
  });

  Future<void> cameraIdle(WidgetTester tester, PinLatLng p) async {
    idle!(p);
    await tester.pump(const Duration(milliseconds: 600));
    await settle(tester);
  }

  Future<void> tapSave(WidgetTester tester) async {
    final form = find.descendant(of: find.byType(ListView), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('address.save')), 200, scrollable: form);
    await tester.ensureVisible(find.byKey(const Key('address.save')));
    await tester.pump();
    await tester.tap(find.byKey(const Key('address.save')));
    await settle(tester);
  }

  testWidgets('lookup fills governorate / district / street; save → PUT body → back to the hub', (tester) async {
    await pump(tester);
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
    await pump(tester);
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

  String text(WidgetTester tester, String field) => tester.widget<TextField>(find.byKey(Key('address.$field'))).controller!.text;

  String? errorOf(WidgetTester tester, String field) => tester.widget<TextField>(find.byKey(Key('address.$field'))).decoration!.errorText;

  testWidgets('row 8: 200 fills, pin moves, 503 → the auto-filled fields are cleared and required, nothing sent', (tester) async {
    await pump(tester);
    await cameraIdle(tester, (lat: 30.0444, lng: 31.2357));
    expect(text(tester, 'governorate'), 'Cairo');
    expect(text(tester, 'district'), 'Downtown');
    expect(text(tester, 'street'), 'Talaat Harb');
    await tester.enterText(find.byKey(const Key('address.building')), '12');
    await tester.enterText(find.byKey(const Key('address.floor')), '3');

    api.lookupReply = FakeReply.problem(503, 'GEOCODING_UNAVAILABLE', retryable: true, headers: {'Retry-After': '30'});
    await cameraIdle(tester, (lat: 29.9602, lng: 31.2569)); // Maadi
    expect(api.lookupCalls, 2);
    expect(find.text("Couldn't find the address — type it in"), findsOneWidget);
    expect(text(tester, 'governorate'), isEmpty);
    expect(text(tester, 'district'), isEmpty);
    expect(text(tester, 'street'), isEmpty);
    expect(text(tester, 'building'), '12', reason: 'never touched');
    expect(text(tester, 'floor'), '3', reason: 'never touched');

    await tapSave(tester);
    for (final f in ['governorate', 'district', 'street']) {
      expect(errorOf(tester, f), 'Required', reason: f);
    }
    expect(errorOf(tester, 'building'), isNull);
    expect(api.paths.where((p) => p == '/api/identity/me/address'), isEmpty);

    await tester.enterText(find.byKey(const Key('address.governorate')), 'Cairo');
    await tester.enterText(find.byKey(const Key('address.district')), 'Maadi');
    await tester.enterText(find.byKey(const Key('address.street')), 'Road 9');
    await tapSave(tester);
    expect(api.bodies.last['home'], {'lat': 29.9602, 'lng': 31.2569});
    expect(api.bodies.last['district'], 'Maadi');
    expect(api.bodies.last['street'], 'Road 9');
    expect(api.bodies.last['building'], '12');
  });

  testWidgets('row 8: 200 fills, user edits Street, pin moves, 503 → Street keeps the typed text, the other two are cleared', (
    tester,
  ) async {
    await pump(tester);
    await cameraIdle(tester, (lat: 30.0444, lng: 31.2357));
    await tester.enterText(find.byKey(const Key('address.street')), 'Road 9');

    api.lookupReply = FakeReply.problem(503, 'GEOCODING_UNAVAILABLE', retryable: true);
    await cameraIdle(tester, (lat: 29.9602, lng: 31.2569));
    expect(find.text("Couldn't find the address — type it in"), findsOneWidget);
    expect(text(tester, 'street'), 'Road 9');
    expect(text(tester, 'governorate'), isEmpty);
    expect(text(tester, 'district'), isEmpty);

    // A later successful lookup fills the fields as before.
    api.lookupReply = null;
    await cameraIdle(tester, (lat: 30.0444, lng: 31.2357));
    expect(text(tester, 'governorate'), 'Cairo');
    expect(text(tester, 'district'), 'Downtown');
    expect(text(tester, 'street'), 'Talaat Harb');
  });

  testWidgets('GPS fix (even a mocked one) moves the pin there; the PUT sends that point', (tester) async {
    geo
      ..serviceEnabled = true
      ..permission = LocationPermission.whileInUse
      ..fix = position(30.0626, 31.2497, mocked: true);
    await pump(tester);
    await tester.pump(const Duration(milliseconds: 600));
    await settle(tester);

    expect(map.moves, [(lat: 30.0626, lng: 31.2497)]);
    expect(find.byKey(const Key('pin.useMyLocation')), findsNothing);
    expect(find.byKey(const Key('address.explainLocation')), findsNothing, reason: 'already granted: no explanation');
    expect(find.textContaining(RegExp('mock', caseSensitive: false)), findsNothing, reason: 'R5: nothing shown about mock location');
    expect(api.lookupCalls, 1);

    await tester.enterText(find.byKey(const Key('address.building')), '7');
    await tapSave(tester);
    expect(api.bodies.last['home'], {'lat': 30.0626, 'lng': 31.2497});
  });

  testWidgets('permission not granted yet: explanation first; "Not now" → Cairo + chip, nothing requested', (tester) async {
    geo.serviceEnabled = true;
    await pump(tester);
    expect(find.byKey(const Key('address.explainLocation')), findsOneWidget);
    expect(find.text('Use your location?'), findsOneWidget);
    await tester.tap(find.text('Not now'));
    await settle(tester);
    expect(geo.requests, 0);
    expect(map.moves, isEmpty);
    expect(find.byKey(const Key('pin.useMyLocation')), findsOneWidget);
  });

  testWidgets('"Use my location" → explain → Continue → denied forever → settings offer → Open settings', (tester) async {
    geo
      ..serviceEnabled = true
      ..afterRequest = LocationPermission.deniedForever;
    await pump(tester);
    await tester.tap(find.text('Not now'));
    await settle(tester);

    await tester.tap(find.byKey(const Key('pin.useMyLocation')));
    await settle(tester);
    await tester.tap(find.text('Continue'));
    await settle(tester);
    expect(geo.requests, 1);
    expect(find.byKey(const Key('address.locationSettings')), findsOneWidget);
    await tester.tap(find.text('Open settings'));
    await settle(tester);
    expect(geo.appSettingsOpened, 1);
    expect(find.byKey(const Key('pin.useMyLocation')), findsOneWidget);
  });
}
