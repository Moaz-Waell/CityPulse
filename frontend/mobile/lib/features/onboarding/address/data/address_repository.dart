import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/features/onboarding/address/domain/home_address.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'address_repository.g.dart';

/// Identity `Address` + `Profile` calls for the home address (SAD Table 4.3,
/// P2-01 R4–R5). Both throw the server's `Problem` (503
/// `GEOCODING_UNAVAILABLE` → the picker switches to manual entry).
class AddressRepository {
  new(this._client);

  final ApiClient _client;

  static const lookupPath = '/api/identity/address/lookup';
  static const saveAddressPath = '/api/identity/me/address';

  Future<AddressSuggestion> lookup(double lat, double lng) async {
    final json = await _client.get(lookupPath, query: {'lat': lat, 'lng': lng});
    return json is Map<String, dynamic> ? AddressSuggestion.fromJson(json) : const AddressSuggestion();
  }

  /// `PUT /me/address` → 200 `{address}`.
  Future<void> save(HomeAddress address) async {
    await _client.put(saveAddressPath, body: address.toJson());
  }
}

@riverpod
AddressRepository addressRepository(Ref ref) => AddressRepository(ref.watch(apiClientProvider));
