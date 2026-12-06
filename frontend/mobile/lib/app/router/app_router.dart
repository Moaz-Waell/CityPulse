import 'package:citypulse_mobile/app/router/role_guard.dart';
import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/design_system/dev_kit/dev_kit_screen.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/login_screen.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/splash_screen.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/staff_use_web_screen.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/citizen_home_screen.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/screens/crew_home_screen.dart';
import 'package:citypulse_mobile/features/onboarding/presentation/screens/onboarding_screen.dart';
import 'package:citypulse_mobile/features/sos/presentation/screens/sos_screen.dart';
import 'package:flutter/foundation.dart';
import 'package:go_router/go_router.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'app_router.g.dart';

/// `go_router` configuration. Redirects come from [roleRedirect]; the router
/// re-evaluates whenever the session changes.
@Riverpod(keepAlive: true)
GoRouter appRouter(Ref ref) {
  final session = ValueNotifier<SessionState>(ref.read(sessionControllerProvider));
  ref
    ..listen(sessionControllerProvider, (_, next) => session.value = next)
    ..onDispose(session.dispose);

  final router = GoRouter(
    initialLocation: Routes.splash,
    refreshListenable: session,
    redirect: (context, state) => roleRedirect(session.value, state.matchedLocation, devKitEnabled: kDebugMode),
    routes: [
      GoRoute(path: Routes.splash, builder: (context, state) => const SplashScreen()),
      GoRoute(path: Routes.login, builder: (context, state) => const LoginScreen()),
      GoRoute(path: Routes.onboarding, builder: (context, state) => const OnboardingScreen()),
      GoRoute(path: Routes.home, builder: (context, state) => const CitizenHomeScreen()),
      GoRoute(path: Routes.sos, builder: (context, state) => const SosScreen()),
      GoRoute(path: Routes.crew, builder: (context, state) => const CrewHomeScreen()),
      GoRoute(path: Routes.staffUseWeb, builder: (context, state) => const StaffUseWebScreen()),
      if (kDebugMode) GoRoute(path: Routes.devKit, builder: (context, state) => const DevKitScreen()),
    ],
  );
  ref.onDispose(router.dispose);
  return router;
}
