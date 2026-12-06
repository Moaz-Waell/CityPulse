import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:meta/meta.dart';

/// The four onboarding steps (P2-04 R3).
enum OnboardingStepId { account, address, identity, review }

/// How a step is shown on the hub.
enum OnboardingStepState {
  /// Check mark.
  done,

  /// The next thing to do (its action is the primary button).
  current,

  /// Later.
  upcoming,

  /// Review in progress (KYC `PENDING`).
  waiting,

  /// Review failed (KYC `REJECTED`): the identity step is current again.
  rejected,
}

@immutable
class OnboardingStep {
  const new(this.id, this.state);

  final OnboardingStepId id;
  final OnboardingStepState state;

  @override
  bool operator ==(Object other) => other is OnboardingStep && other.id == id && other.state == state;

  @override
  int get hashCode => Object.hash(id, state);

  @override
  String toString() => 'OnboardingStep(${id.name}: ${state.name})';
}

/// Hub state from `GET /me` (address) and the session's `kyc_status`.
@immutable
class OnboardingProgress {
  const new _(this.steps, this.next);

  factory from({required bool hasAddress, required KycStatus kycStatus}) {
    final submitted = kycStatus == KycStatus.pending || kycStatus == KycStatus.verified;
    final OnboardingStepId? next;
    if (!hasAddress) {
      next = OnboardingStepId.address;
    } else if (!submitted) {
      next = OnboardingStepId.identity;
    } else {
      next = null;
    }
    OnboardingStepState stateOf(OnboardingStepId id, bool done) => done
        ? OnboardingStepState.done
        : id == next
        ? OnboardingStepState.current
        : OnboardingStepState.upcoming;
    return OnboardingProgress._([
      const OnboardingStep(OnboardingStepId.account, OnboardingStepState.done),
      OnboardingStep(OnboardingStepId.address, stateOf(OnboardingStepId.address, hasAddress)),
      OnboardingStep(OnboardingStepId.identity, stateOf(OnboardingStepId.identity, submitted)),
      OnboardingStep(OnboardingStepId.review, switch (kycStatus) {
        KycStatus.pending => OnboardingStepState.waiting,
        KycStatus.rejected => OnboardingStepState.rejected,
        KycStatus.verified => OnboardingStepState.done,
        KycStatus.unverified => OnboardingStepState.upcoming,
      }),
    ], next);
  }

  final List<OnboardingStep> steps;

  /// The step whose action is the primary button; `null` while waiting.
  final OnboardingStepId? next;

  OnboardingStepState stateOf(OnboardingStepId id) => steps.firstWhere((s) => s.id == id).state;
}
