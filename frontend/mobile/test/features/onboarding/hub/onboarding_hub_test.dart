import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/features/onboarding/hub/domain/onboarding_progress.dart';
import 'package:citypulse_mobile/features/onboarding/hub/presentation/kyc_placeholder_screen.dart';
import 'package:citypulse_mobile/features/onboarding/hub/presentation/onboarding_hub_screen.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/fake_http.dart';
import '../../../helpers/fake_onboarding_api.dart';
import '../onboarding_test_app.dart';

void main() {
  group('OnboardingProgress', () {
    OnboardingStepState s(OnboardingProgress p, OnboardingStepId id) => p.stateOf(id);

    test('new account: account done, address next, identity upcoming', () {
      final p = OnboardingProgress.from(hasAddress: false, kycStatus: KycStatus.unverified);
      expect(s(p, OnboardingStepId.account), OnboardingStepState.done);
      expect(s(p, OnboardingStepId.address), OnboardingStepState.current);
      expect(s(p, OnboardingStepId.identity), OnboardingStepState.upcoming);
      expect(s(p, OnboardingStepId.review), OnboardingStepState.upcoming);
      expect(p.next, OnboardingStepId.address);
    });

    test('address saved: identity is next', () {
      final p = OnboardingProgress.from(hasAddress: true, kycStatus: KycStatus.unverified);
      expect(s(p, OnboardingStepId.address), OnboardingStepState.done);
      expect(s(p, OnboardingStepId.identity), OnboardingStepState.current);
      expect(p.next, OnboardingStepId.identity);
    });

    test('PENDING: waiting, no next step', () {
      final p = OnboardingProgress.from(hasAddress: true, kycStatus: KycStatus.pending);
      expect(s(p, OnboardingStepId.identity), OnboardingStepState.done);
      expect(s(p, OnboardingStepId.review), OnboardingStepState.waiting);
      expect(p.next, isNull);
    });

    test('REJECTED: identity check is next again, review shows rejected', () {
      final p = OnboardingProgress.from(hasAddress: true, kycStatus: KycStatus.rejected);
      expect(s(p, OnboardingStepId.identity), OnboardingStepState.current);
      expect(s(p, OnboardingStepId.review), OnboardingStepState.rejected);
      expect(p.next, OnboardingStepId.identity);
    });
  });

  group('OnboardingHubScreen', () {
    List<RouteBase> routes() => [
      GoRoute(
        path: Routes.onboarding,
        builder: (context, state) => const OnboardingHubScreen(),
        routes: [
          stubRoute(child(Routes.onboardingAddress), 'ADDRESS'),
          GoRoute(path: child(Routes.onboardingKyc), builder: (context, state) => const KycPlaceholderScreen()),
        ],
      ),
      stubRoute(Routes.sos, 'SOS'),
    ];

    testWidgets('no address: step 2 is the primary button; SOS bar visible (D6-3)', (tester) async {
      final api = FakeOnboardingApi();
      await pumpOnboarding(tester, api: api, routes: routes(), initial: Routes.onboarding);
      expect(find.byKey(const Key('hub.step.account.done')), findsOneWidget);
      expect(find.byKey(const Key('hub.step.address.current')), findsOneWidget);
      expect(find.text('Add home address'), findsOneWidget);
      expect(find.text('Emergency SOS'), findsOneWidget);

      await tester.tap(find.byKey(const Key('hub.next')));
      await tester.pumpAndSettle();
      expect(find.text('ADDRESS'), findsOneWidget);
    });

    testWidgets('GET /me has an address: step 2 checked, identity check opens the P2-05 placeholder', (tester) async {
      final api = FakeOnboardingApi()
        ..meReply = FakeReply.json(200, {
          'id': 'u',
          'full_name': 'Nour',
          'role': 'CITIZEN',
          'kyc_status': 'UNVERIFIED',
          'address': {'governorate': 'Cairo'},
        });
      await pumpOnboarding(tester, api: api, routes: routes(), initial: Routes.onboarding);
      expect(find.byKey(const Key('hub.step.address.done')), findsOneWidget);
      expect(find.byKey(const Key('hub.step.identity.current')), findsOneWidget);
      await tester.tap(find.byKey(const Key('hub.next')));
      await tester.pumpAndSettle();
      expect(find.text('Identity check — coming next'), findsOneWidget);
    });

    testWidgets('KYC PENDING (session): waiting for review, no primary button', (tester) async {
      final api = FakeOnboardingApi()
        ..meReply = FakeReply.json(200, {
          'id': 'u',
          'full_name': 'N',
          'role': 'CITIZEN',
          'kyc_status': 'PENDING',
          'address': <String, Object?>{},
        });
      await pumpOnboarding(tester, api: api, routes: routes(), initial: Routes.onboarding, kyc: KycStatus.pending);
      expect(find.byKey(const Key('hub.step.review.waiting')), findsOneWidget);
      expect(find.byKey(const Key('hub.next')), findsNothing);
    });

    testWidgets('GET /me fails: "Try again" refetches', (tester) async {
      final api = FakeOnboardingApi()..meReply = const FakeReply.offline();
      await pumpOnboarding(tester, api: api, routes: routes(), initial: Routes.onboarding);
      expect(find.text("Couldn't load your progress."), findsOneWidget);
      api.meReply = null;
      await tester.tap(find.byKey(const Key('hub.retry')));
      await settle(tester);
      expect(find.text("Couldn't load your progress."), findsNothing);
    });

    testWidgets('Arabic: RTL', (tester) async {
      await pumpOnboarding(tester, api: FakeOnboardingApi(), routes: routes(), initial: Routes.onboarding, locale: const Locale('ar'));
      expect(find.text('إعداد حسابك'), findsOneWidget);
      expect(Directionality.of(tester.element(find.byType(OnboardingHubScreen))), TextDirection.rtl);
    });
  });
}
