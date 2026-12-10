import 'package:citypulse_mobile/app/router/role_guard.dart';
import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/design_system/dev_kit/dev_kit_screen.dart';
import 'package:citypulse_mobile/core/notifications/push_registration.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/login_screen.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/reset_screens.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/splash_screen.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/staff_use_web_screen.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/citizen_home_screen.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/receipt_screen.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/report_screen.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/screens/completion_camera_screen.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/screens/crew_home_screen.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/screens/work_order_detail_screen.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/screens/dispute_screen.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/screens/my_tickets_screen.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/screens/ticket_detail_screen.dart';
import 'package:citypulse_mobile/features/onboarding/account/presentation/screens/signup_screens.dart';
import 'package:citypulse_mobile/features/onboarding/address/presentation/screens/address_screen.dart';
import 'package:citypulse_mobile/features/onboarding/hub/presentation/onboarding_hub_screen.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_routes.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/screens/kyc_intro_screen.dart';
import 'package:citypulse_mobile/features/sos/presentation/screens/sos_screen.dart';
import 'package:citypulse_mobile/features/sos/presentation/screens/sos_status_screen.dart';
import 'package:flutter/foundation.dart';
import 'package:go_router/go_router.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'app_router.g.dart';

/// Last path segment of a nested route ([Routes] holds full paths).
String _child(String fullPath) => fullPath.substring(fullPath.lastIndexOf('/') + 1);

/// `go_router` configuration. Redirects come from [roleRedirect]; the router
/// re-evaluates whenever the session changes.
///
/// Sign-up, reset and onboarding sub-screens are child routes of their flow's
/// first screen, so `context.go('/signup/otp')` keeps `/signup` underneath
/// (system back returns to the phone step).
@Riverpod(keepAlive: true)
GoRouter appRouter(Ref ref) {
  final session = ValueNotifier<SessionState>(ref.read(sessionControllerProvider));
  // Cold-start push tap (P5-04 R6, §18 follow-up): a notification tapped
  // while the session is restoring (or signed out) is held here, so it is
  // not lost to /splash → /home; see [launchRedirect].
  final launch = LaunchRouteHold();
  ref
    ..listen(sessionControllerProvider, (_, next) => session.value = next)
    ..listen(pushOpenedEventsProvider, (_, next) {
      final event = next.value;
      if (event != null) launch.offer(session.value, event.route);
    })
    ..onDispose(session.dispose);

  final router = GoRouter(
    initialLocation: Routes.splash,
    refreshListenable: session,
    redirect: (context, state) => launchRedirect(launch, session.value, state.matchedLocation, devKitEnabled: kDebugMode),
    routes: [
      GoRoute(path: Routes.splash, builder: (context, state) => const SplashScreen()),
      GoRoute(path: Routes.login, builder: (context, state) => const LoginScreen()),
      GoRoute(
        path: Routes.signup,
        builder: (context, state) => const SignupPhoneScreen(),
        routes: [
          GoRoute(path: _child(Routes.signupOtp), builder: (context, state) => const SignupOtpScreen()),
          GoRoute(path: _child(Routes.signupDetails), builder: (context, state) => const SignupDetailsScreen()),
        ],
      ),
      GoRoute(
        path: Routes.resetPhone,
        builder: (context, state) => const ResetPhoneScreen(),
        routes: [
          GoRoute(path: _child(Routes.resetOtp), builder: (context, state) => const ResetOtpScreen()),
          GoRoute(path: _child(Routes.resetPassword), builder: (context, state) => const ResetPasswordScreen()),
        ],
      ),
      GoRoute(
        path: Routes.onboarding,
        builder: (context, state) => const OnboardingHubScreen(),
        routes: [
          GoRoute(path: _child(Routes.onboardingAddress), builder: (context, state) => const AddressScreen()),
          GoRoute(path: _child(Routes.onboardingKyc), builder: (context, state) => const KycIntroScreen(), routes: kycChildRoutes),
        ],
      ),
      GoRoute(path: Routes.home, builder: (context, state) => const CitizenHomeScreen()),
      // Civic reporting (P3-03).
      GoRoute(path: Routes.report, builder: (context, state) => const ReportScreen()),
      GoRoute(
        path: Routes.receiptPattern,
        builder: (context, state) => ReceiptScreen(receiptId: state.pathParameters['receiptId']!),
      ),
      GoRoute(
        path: Routes.tickets,
        builder: (context, state) => const MyTicketsScreen(),
        routes: [
          GoRoute(
            path: ':ticketId',
            builder: (context, state) => TicketDetailScreen(ticketId: state.pathParameters['ticketId']!),
            // Dispute flow (P5-04): the detail stays underneath.
            routes: [
              GoRoute(
                path: _child(Routes.ticketDisputePattern),
                builder: (context, state) => DisputeScreen(ticketId: state.pathParameters['ticketId']!),
              ),
            ],
          ),
        ],
      ),
      GoRoute(path: Routes.sos, builder: (context, state) => const SosScreen()),
      // SOS status (P4-05): any signed-in citizen, any KYC status (D6-3).
      GoRoute(
        path: Routes.sosAlertPattern,
        builder: (context, state) => SosStatusScreen(alertId: state.pathParameters['alertId']!),
      ),
      // Field crew (P5-03): list → work order → completion camera (WORKER only, role guard).
      GoRoute(
        path: Routes.crew,
        builder: (context, state) => const CrewHomeScreen(),
        routes: [
          GoRoute(
            path: 'work-orders/:workOrderId',
            builder: (context, state) => WorkOrderDetailScreen(workOrderId: state.pathParameters['workOrderId']!),
            routes: [
              GoRoute(
                path: _child(Routes.crewCompletionPattern),
                builder: (context, state) => CompletionCameraScreen(workOrderId: state.pathParameters['workOrderId']!),
              ),
            ],
          ),
        ],
      ),
      GoRoute(path: Routes.staffUseWeb, builder: (context, state) => const StaffUseWebScreen()),
      if (kDebugMode) GoRoute(path: Routes.devKit, builder: (context, state) => const DevKitScreen()),
    ],
  );
  ref.onDispose(router.dispose);
  return router;
}

/// The route of a push tapped before the session was ready (P5-04 R6).
/// Only push routes are held — never an arbitrary location — and only
/// until the first ready session uses or drops it.
class LaunchRouteHold {
  String? _route;

  String? get route => _route;

  /// Holds [route] while [session] is restoring or signed out; a ready
  /// session navigates straight away (the app's own listener does that).
  void offer(SessionState session, String route) {
    if (session.restoring || !session.loggedIn) _route = route;
  }

  /// Takes the held route (once).
  String? take() {
    final r = _route;
    _route = null;
    return r;
  }
}

/// [roleRedirect] plus the held launch route: once the session is ready, go
/// to the held route if the role may open it (else drop it).
String? launchRedirect(LaunchRouteHold hold, SessionState session, String location, {required bool devKitEnabled}) {
  if (hold.route != null && !session.restoring && session.loggedIn) {
    final target = hold.take()!;
    if (roleRedirect(session, target, devKitEnabled: devKitEnabled) == null) return target == location ? null : target;
  }
  return roleRedirect(session, location, devKitEnabled: devKitEnabled);
}
