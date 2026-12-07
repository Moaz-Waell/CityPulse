import 'package:citypulse_mobile/features/auth/domain/otp_flow.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// Paths of one OTP flow's screens.
@immutable
class OtpFlowPaths {
  const new({required this.phone, required this.otp, required this.details});

  final String phone;
  final String otp;
  final String details;

  /// Goes to [step] (`null` and [OtpFlowStep.done] do nothing: the caller
  /// handles the end of the flow).
  void go(BuildContext context, OtpFlowStep? step) {
    if (!context.mounted) return;
    final path = switch (step) {
      OtpFlowStep.phone => phone,
      OtpFlowStep.otp => otp,
      OtpFlowStep.details => details,
      OtpFlowStep.done || null => null,
    };
    if (path != null) context.go(path);
  }
}

/// An OTP or details screen opened without a sent code (deep link, restart)
/// goes back to the phone screen after the first frame.
void returnToPhoneIfNoChallenge(BuildContext context, OtpFlowState state, String phonePath) {
  if (state.hasChallenge || state.finished) return;
  WidgetsBinding.instance.addPostFrameCallback((_) {
    if (context.mounted) context.go(phonePath);
  });
}
