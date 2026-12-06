import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/onboarding/address/data/address_repository.dart';
import 'package:citypulse_mobile/features/onboarding/address/domain/home_address.dart';
import 'package:citypulse_mobile/features/onboarding/hub/data/onboarding_profile_repository.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'address_save_controller.g.dart';

/// State of the address form's "Save address".
@immutable
class AddressSaveState {
  const new({this.saving = false, this.issues = const {}, this.problem, this.saved = false});

  final bool saving;

  /// Field errors from the client check (shown under each field).
  final Map<AddressField, AddressFieldIssue> issues;

  /// Server / network failure of the PUT.
  final Problem? problem;
  final bool saved;
}

/// Validates the draft (P2-01 R5 limits) and `PUT /me/address`; on 200 the
/// hub's `GET /me` is refreshed so step 2 shows its check mark.
@riverpod
class AddressSaveController extends _$AddressSaveController {
  @override
  AddressSaveState build() => const AddressSaveState();

  /// `true` when saved.
  Future<bool> save(HomeAddressDraft draft) async {
    if (state.saving) return false;
    final issues = draft.validate();
    if (issues.isNotEmpty) {
      state = AddressSaveState(issues: issues);
      return false;
    }
    state = const AddressSaveState(saving: true);
    try {
      await ref.read(addressRepositoryProvider).save(draft.toAddress());
    } on Problem catch (p) {
      if (ref.mounted) state = AddressSaveState(problem: p);
      return false;
    }
    if (!ref.mounted) return true;
    ref.invalidate(onboardingHasAddressProvider);
    state = const AddressSaveState(saved: true);
    return true;
  }
}
