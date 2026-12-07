import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'onboarding_profile_repository.g.dart';

/// `GET /api/identity/me` through the app's API client: the hub only needs
/// to know whether a home address is saved (P2-04 R3).
class OnboardingProfileRepository {
  new(this._client);

  final ApiClient _client;

  static const mePath = '/api/identity/me';

  Future<bool> hasHomeAddress() async {
    final json = await _client.get(mePath);
    return json is Map<String, dynamic> && json['address'] is Map;
  }
}

@riverpod
OnboardingProfileRepository onboardingProfileRepository(Ref ref) => OnboardingProfileRepository(ref.watch(apiClientProvider));

/// The hub shows its own "Try again"; no automatic retries.
Duration? _noRetry(int retryCount, Object error) => null;

/// Whether `GET /me` has an `address`. Invalidate after saving the address.
@Riverpod(retry: _noRetry)
Future<bool> onboardingHasAddress(Ref ref) => ref.watch(onboardingProfileRepositoryProvider).hasHomeAddress();
