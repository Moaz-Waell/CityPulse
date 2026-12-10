/// Route paths. Keep in sync with `app_router.dart` and `role_guard.dart`.
abstract final class Routes {
  /// Start-up while the stored session is checked (no flash of `/login`).
  static const splash = '/splash';
  static const login = '/login';

  // Sign-up (P2-04 R1) — reachable without a session only.
  static const signup = '/signup';
  static const signupOtp = '/signup/otp';
  static const signupDetails = '/signup/details';

  // Forgot password (P2-04 R2) — reachable without a session only.
  static const resetPhone = '/reset';
  static const resetOtp = '/reset/otp';
  static const resetPassword = '/reset/password';

  /// Onboarding hub (CITIZEN not VERIFIED).
  static const onboarding = '/onboarding';
  static const onboardingAddress = '/onboarding/address';

  /// Identity check (P2-05 replaces the placeholder builder).
  static const onboardingKyc = '/onboarding/kyc';
  static const home = '/home';

  // Civic reporting (P3-03) — VERIFIED citizens.
  static const report = '/report';

  /// `/report/receipt/:receiptId` (a top-level route: the finished flow is not underneath).
  static const receiptPattern = '/report/receipt/:receiptId';
  static String receipt(String receiptId) => '/report/receipt/$receiptId';

  /// My reports; `citypulse://tickets` (REPORT_FAILED push).
  static const tickets = '/tickets';
  static const ticketPattern = '/tickets/:ticketId';

  /// One ticket; `citypulse://tickets/{ticket_id}` (REPORT_ACCEPTED / REPORT_MERGED push).
  static String ticket(String ticketId) => '/tickets/$ticketId';

  /// `/tickets/:ticketId/dispute` (P5-04): reason → in-app camera → send.
  static const ticketDisputePattern = '/tickets/:ticketId/dispute';
  static String ticketDispute(String ticketId) => '/tickets/$ticketId/dispute';

  /// Where a VERIFIED citizen may go (besides `/sos`).
  static const List<String> verifiedCitizenRoots = [home, report, tickets];

  /// Always reachable for a signed-in citizen, whatever the KYC status (D6-3).
  static const sos = '/sos';

  /// `/sos/alert/:alertId`: the SOS status screen (P4-05). Top-level, so system
  /// back never lands on `/sos` (which would re-attach straight back here).
  static const sosAlertPattern = '/sos/alert/:alertId';
  static String sosAlert(String alertId) => '/sos/alert/$alertId';
  static const crew = '/crew';

  /// `/crew/work-orders/:workOrderId` (P5-03): one work order;
  /// `citypulse://work-orders/{work_order_id}` (WORK_ORDER_ASSIGNED push, P5-04).
  static const crewWorkOrderPattern = '/crew/work-orders/:workOrderId';
  static String crewWorkOrder(String workOrderId) => '/crew/work-orders/$workOrderId';

  /// `/crew/work-orders/:workOrderId/complete` (P5-03): the completion camera.
  static const crewCompletionPattern = '/crew/work-orders/:workOrderId/complete';
  static String crewCompletion(String workOrderId) => '/crew/work-orders/$workOrderId/complete';
  static const staffUseWeb = '/staff-use-web';

  /// Debug builds only.
  static const devKit = '/dev/kit';

  /// Paths a signed-out user may open: `/login` and the sign-up / reset flows.
  static const List<String> publicRoots = [login, signup, resetPhone];
}
