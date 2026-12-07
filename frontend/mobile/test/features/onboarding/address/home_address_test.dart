import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/features/onboarding/address/data/address_repository.dart';
import 'package:citypulse_mobile/features/onboarding/address/domain/home_address.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../../helpers/fake_http.dart';
import '../../../helpers/fake_onboarding_api.dart';
import '../../../helpers/fake_session.dart';

void main() {
  const full = HomeAddressDraft(
    lat: 30.0444,
    lng: 31.2357,
    governorate: ' Cairo ',
    district: 'Qasr El Nil',
    street: 'Tahrir Square',
    building: '12',
    floor: '3',
  );

  group('HomeAddressDraft.validate (P2-01 R5 limits)', () {
    test('valid draft → no issues', () => expect(full.validate(), isEmpty));

    test('governorate, district, street, building required (blank = empty)', () {
      const empty = HomeAddressDraft(lat: 30, lng: 31, governorate: '  ');
      expect(empty.validate(), {
        AddressField.governorate: AddressFieldIssue.required,
        AddressField.district: AddressFieldIssue.required,
        AddressField.street: AddressFieldIssue.required,
        AddressField.building: AddressFieldIssue.required,
      });
    });

    test('required fields ≤ 100, floor/apartment ≤ 20', () {
      final long = HomeAddressDraft(
        lat: 30,
        lng: 31,
        governorate: 'x' * 101,
        district: 'x' * 100,
        street: 's',
        building: 'b',
        floor: 'f' * 21,
        apartment: 'a' * 20,
      );
      expect(long.validate(), {AddressField.governorate: AddressFieldIssue.tooLong, AddressField.floor: AddressFieldIssue.tooLong});
    });
  });

  group('PUT /me/address body', () {
    test('shape: home {lat, lng}, trimmed text, empty optionals → null (never "")', () {
      expect(full.toAddress().toJson(), {
        'home': {'lat': 30.0444, 'lng': 31.2357},
        'governorate': 'Cairo',
        'district': 'Qasr El Nil',
        'street': 'Tahrir Square',
        'building': '12',
        'floor': '3',
        'apartment': null,
      });
    });

    test('AddressRepository.save sends it with PUT; lookup reads nullable fields', () async {
      final api = FakeOnboardingApi()..lookupReply = FakeReply.json(200, {'governorate': 'القاهرة', 'district': null, 'street': ''});
      final adapter = FakeAdapter(api.handle);
      final repo = AddressRepository(ApiClient(Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = adapter));

      await repo.save(full.toAddress());
      expect(adapter.requests.single.method, 'PUT');
      expect(adapter.requests.single.path, '/api/identity/me/address');
      expect(api.bodies.single['apartment'], isNull);
      expect(api.bodies.single['home'], {'lat': 30.0444, 'lng': 31.2357});

      final s = await repo.lookup(30.0444, 31.2357);
      expect(adapter.requests.last.queryParameters, {'lat': 30.0444, 'lng': 31.2357});
      expect(s.governorate, 'القاهرة');
      expect(s.district, isNull);
      expect(s.street, isNull);
    });

    test('toString never contains the address', () {
      expect(full.toString(), isNot(contains('Tahrir')));
      expect(full.toAddress().toString(), isNot(contains('Tahrir')));
    });
  });
}
