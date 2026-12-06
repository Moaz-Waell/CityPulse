import 'dart:async';

import 'package:citypulse_mobile/core/design_system/components/cp_address_pin_picker.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/pump_app.dart';

const _talaatHarb = PinAddress(governorate: 'Cairo', district: 'Downtown', street: 'Talaat Harb');

/// Records lookups; each answer comes from [answer] (default: Talaat Harb).
class FakeLookup {
  final List<PinLatLng> calls = [];
  Future<PinAddress> Function(PinLatLng p)? answer;

  Future<PinAddress> call(PinLatLng p) {
    calls.add(p);
    return answer?.call(p) ?? Future.syncValue(_talaatHarb);
  }
}

/// [PinMapController] without a platform view: `moveTo` reports camera idle.
class FakePinMap implements PinMapController {
  ValueChanged<PinLatLng>? onIdle;
  final List<PinLatLng> moves = [];

  @override
  Future<void> moveTo(PinLatLng point) async {
    moves.add(point);
    onIdle?.call(point);
  }
}

void main() {
  // testWidgets gives fake time: tester.pump(d) runs the 600 ms debounce.
  group('AddressPinLogic', () {
    testWidgets('debounce: 5 camera-idle events within 600 ms → one lookup, for the last position', (tester) async {
      final lookup = FakeLookup();
      final logic = AddressPinLogic(lookup: lookup.call);
      addTearDown(logic.dispose);
      for (var i = 0; i < 5; i++) {
        logic.onCameraIdle((lat: 30.0 + i / 100, lng: 31.2));
        await tester.pump(const Duration(milliseconds: 100));
      }
      expect(lookup.calls, isEmpty);
      expect(logic.status, PinLookupStatus.loading);
      await tester.pump(const Duration(milliseconds: 600));
      expect(lookup.calls, [(lat: 30.04, lng: 31.2)]);
      expect(logic.status, PinLookupStatus.found);
      expect(logic.address, _talaatHarb);
      expect(logic.center, (lat: 30.04, lng: 31.2));
    });

    testWidgets('latest wins: a slow older answer arriving last is ignored', (tester) async {
      final first = Completer<PinAddress>();
      final second = Completer<PinAddress>();
      final lookup = FakeLookup()..answer = (p) => p.lat == 1 ? first.future : second.future;
      final logic = AddressPinLogic(lookup: lookup.call);
      addTearDown(logic.dispose);

      logic.onCameraIdle((lat: 1, lng: 1));
      await tester.pump(const Duration(milliseconds: 600));
      logic.onCameraIdle((lat: 2, lng: 2));
      await tester.pump(const Duration(milliseconds: 600));
      expect(lookup.calls, hasLength(2));

      second.complete(const PinAddress(street: 'New street'));
      await tester.pump();
      first.complete(const PinAddress(street: 'Old street'));
      await tester.pump();
      expect(logic.address?.street, 'New street');
    });

    testWidgets('503 GEOCODING_UNAVAILABLE (any error) → failed + manual; a later success clears manual', (tester) async {
      final lookup = FakeLookup()..answer = (_) => Future.error(StateError('503 GEOCODING_UNAVAILABLE'));
      final logic = AddressPinLogic(lookup: lookup.call);
      addTearDown(logic.dispose);
      logic.onCameraIdle(cpPinCairo);
      await tester.pump(const Duration(milliseconds: 600));
      expect(logic.status, PinLookupStatus.failed);
      expect(logic.manual, isTrue);

      lookup.answer = null;
      logic.onCameraIdle(cpPinCairo);
      await tester.pump(const Duration(milliseconds: 600));
      expect(logic.manual, isFalse);
      expect(logic.status, PinLookupStatus.found);
    });

    testWidgets('timeout → manual', (tester) async {
      final lookup = FakeLookup()..answer = (_) => Completer<PinAddress>().future;
      final logic = AddressPinLogic(lookup: lookup.call, timeout: const Duration(seconds: 2));
      addTearDown(logic.dispose);
      logic.onCameraIdle(cpPinCairo);
      await tester.pump(const Duration(milliseconds: 600));
      expect(logic.status, PinLookupStatus.loading);
      await tester.pump(const Duration(seconds: 2));
      expect(logic.status, PinLookupStatus.failed);
      expect(logic.manual, isTrue);
    });

    testWidgets('recenter moves the map; its idle triggers the lookup', (tester) async {
      final lookup = FakeLookup();
      final map = FakePinMap();
      final logic = AddressPinLogic(lookup: lookup.call);
      addTearDown(logic.dispose);
      map.onIdle = logic.onCameraIdle;
      logic.attach(map);
      await logic.recenter((lat: 30.1, lng: 31.3));
      await tester.pump(const Duration(milliseconds: 600));
      expect(map.moves, [(lat: 30.1, lng: 31.3)]);
      expect(lookup.calls, [(lat: 30.1, lng: 31.3)]);
    });
    testWidgets('recenter before the map exists waits for attach, then moves the camera', (tester) async {
      final lookup = FakeLookup();
      final map = FakePinMap();
      final logic = AddressPinLogic(lookup: lookup.call);
      addTearDown(logic.dispose);
      map.onIdle = logic.onCameraIdle;

      await logic.recenter((lat: 30.1, lng: 31.3));
      expect(logic.center, cpPinCairo, reason: 'the camera has not moved yet');
      logic.attach(map);
      await tester.pump(const Duration(milliseconds: 600));
      expect(map.moves, [(lat: 30.1, lng: 31.3)]);
      expect(logic.center, (lat: 30.1, lng: 31.3));
      expect(lookup.calls, [(lat: 30.1, lng: 31.3)]);
    });
  });

  group('CpAddressPinPicker (fake map, no platform view)', () {
    late FakePinMap map;
    Widget fakeMap(BuildContext context, PinLatLng initial, ValueChanged<PinMapController> onReady, ValueChanged<PinLatLng> onIdle) {
      map.onIdle = onIdle;
      onReady(map);
      return const SizedBox.expand(key: Key('fake.map'));
    }

    setUp(() => map = FakePinMap());

    testWidgets('fixed centre pin + chip: looking → address after idle + 600 ms', (tester) async {
      final logic = AddressPinLogic(lookup: FakeLookup().call);
      addTearDown(logic.dispose);
      await tester.pumpApp(
        SizedBox(
          height: 400,
          child: CpAddressPinPicker(logic: logic, mapBuilder: fakeMap),
        ),
      );
      expect(find.byKey(const Key('pin.centre')), findsOneWidget);
      expect(find.text('Finding the address…'), findsOneWidget);

      map.onIdle!((lat: 30.05, lng: 31.24));
      await tester.pump(const Duration(milliseconds: 600));
      await tester.pump();
      expect(find.text('Talaat Harb, Downtown, Cairo'), findsOneWidget);
      expect(find.byKey(const Key('pin.useMyLocation')), findsNothing);
    });

    testWidgets('failure → "Couldn\'t find the address — type it in"; "Use my location" chip when offered', (tester) async {
      final lookup = FakeLookup()..answer = (_) => Future.error(StateError('offline'));
      final logic = AddressPinLogic(lookup: lookup.call);
      addTearDown(logic.dispose);
      var located = 0;
      await tester.pumpApp(
        SizedBox(
          height: 400,
          child: CpAddressPinPicker(logic: logic, mapBuilder: fakeMap, onUseMyLocation: () => located++),
        ),
      );
      map.onIdle!(cpPinCairo);
      await tester.pump(const Duration(milliseconds: 600));
      await tester.pump();
      expect(find.text("Couldn't find the address — type it in"), findsOneWidget);
      await tester.tap(find.byKey(const Key('pin.useMyLocation')));
      expect(located, 1);
    });

    testWidgets('Arabic: RTL layout, chip text in Arabic', (tester) async {
      final logic = AddressPinLogic(lookup: FakeLookup().call);
      addTearDown(logic.dispose);
      await tester.pumpApp(
        SizedBox(
          height: 400,
          child: CpAddressPinPicker(logic: logic, mapBuilder: fakeMap),
        ),
        locale: const Locale('ar'),
      );
      expect(find.text('جارٍ البحث عن العنوان…'), findsOneWidget);
      expect(Directionality.of(tester.element(find.byKey(const Key('pin.chip')))), TextDirection.rtl);
    });
  });
}
