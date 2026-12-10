import 'package:citypulse_mobile/app/app.dart';
import 'package:citypulse_mobile/app/router/app_router.dart';
import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/auth/session_store.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/features/auth/presentation/screens/login_screen.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/screens/citizen_home_screen.dart';
import 'package:citypulse_mobile/features/crew_work_orders/data/work_orders_api.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/screens/crew_home_screen.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/screens/work_order_detail_screen.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/screens/ticket_detail_screen.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../features/crew_work_orders/crew_fakes.dart' show FakePositions, FakeWorkOrdersRepository, woA;
import '../../features/my_tickets/feedback_harness.dart' show FeedbackFakeApi, ticketA;
import '../../helpers/fake_http.dart';
import '../../helpers/fake_session.dart';
import 'push_registration_test.dart' show FakePushGateway;

/// The worker's `data` maps (architecture.md §20.6).
const Map<String, String> resolvedPush = {
  'template': 'TICKET_RESOLVED',
  'ticket_ref': 'CP-7B1CDEAF',
  'ticket_id': ticketA,
  'deep_link': 'citypulse://tickets/$ticketA',
};
const Map<String, String> assignedPush = {
  'template': 'WORK_ORDER_ASSIGNED',
  'ticket_ref': 'CP-7B1CDEAF',
  'work_order_id': woA,
  'deep_link': 'citypulse://work-orders/$woA',
};

/// The real app + router + SessionController (memory store, fake identity),
/// launched by a notification tap (`getInitialMessage` → [FakePushGateway.initial]).
void main() {
  late ProviderContainer container;
  late FakeIdentity identity;
  late MemorySessionStore store;
  late FakePushGateway gateway;

  setUp(() {
    identity = FakeIdentity();
    store = MemorySessionStore();
    gateway = FakePushGateway();
  });

  Future<void> launch(WidgetTester tester) async {
    tester.view
      ..physicalSize = const Size(1080, 2400)
      ..devicePixelRatio = 2.5;
    addTearDown(tester.view.reset);
    final civic = FeedbackFakeApi();
    final authDio = Dio(apiBaseOptions(baseUrl: testBaseUrl))..httpClientAdapter = FakeAdapter(identity.handle);
    final apiDio = Dio(apiBaseOptions(baseUrl: testBaseUrl))
      ..httpClientAdapter = FakeAdapter(
        (r) => r.path.startsWith('/api/identity/me/devices') ? const FakeReply.noContent() : civic.handle(r),
      );
    container = ProviderContainer(
      overrides: [
        sessionStoreProvider.overrideWithValue(store),
        authDioProvider.overrideWithValue(authDio),
        apiClientProvider.overrideWithValue(ApiClient(apiDio)),
        pushGatewayProvider.overrideWithValue(gateway),
        ticketMapBuilderProvider.overrideWithValue((context, location) => const SizedBox.expand()),
        workOrdersRepositoryProvider.overrideWithValue(FakeWorkOrdersRepository()),
        crewPositionsProvider.overrideWithValue(FakePositions()),
        crewMapBuilderProvider.overrideWithValue((context, site) => const SizedBox.expand()),
      ],
    );
    addTearDown(container.dispose);
    addTearDown(gateway.foreground.close);
    addTearDown(gateway.opened.close);
    addTearDown(gateway.refresh.close);
    await tester.pumpWidget(UncontrolledProviderScope(container: container, child: const CityPulseApp()));
  }

  /// Lets the restore (real Dio futures) and the router settle.
  Future<void> settleRestore(WidgetTester tester) async {
    for (var i = 0; i < 8; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 60)));
      await tester.pump(const Duration(milliseconds: 50));
    }
  }

  String location() => container.read(appRouterProvider).state.uri.toString();

  group('cold start from a notification tap (R6)', () {
    testWidgets('TICKET_RESOLVED: held during restore, then the ticket — not /home', (tester) async {
      store.refreshToken = 'rt-stored';
      identity.refreshDelay = const Duration(milliseconds: 200);
      gateway.initial = resolvedPush;
      await launch(tester);
      await settleRestore(tester);
      expect(location(), Routes.ticket(ticketA));
      expect(find.byType(TicketDetailScreen), findsOneWidget);
      expect(find.byType(CitizenHomeScreen), findsNothing);
    });

    testWidgets('WORK_ORDER_ASSIGNED: a WORKER lands on the crew work-order detail', (tester) async {
      store.refreshToken = 'rt-stored';
      identity
        ..role = UserRole.worker
        ..refreshDelay = const Duration(milliseconds: 200);
      gateway.initial = assignedPush;
      await launch(tester);
      await settleRestore(tester);
      expect(location(), Routes.crewWorkOrder(woA));
      expect(find.byType(WorkOrderDetailScreen), findsOneWidget);
    });

    testWidgets('signed out: /login first, then the held ticket after sign-in', (tester) async {
      gateway.initial = resolvedPush;
      await launch(tester);
      await settleRestore(tester);
      expect(find.byType(LoginScreen), findsOneWidget);
      await tester.runAsync(() => container.read(sessionControllerProvider.notifier).login(testPhone, testPassword));
      await settleRestore(tester);
      expect(location(), Routes.ticket(ticketA));
      expect(find.byType(TicketDetailScreen), findsOneWidget);
    });

    testWidgets('a role that may not open the held route drops it (citizen push, WORKER session)', (tester) async {
      store.refreshToken = 'rt-stored';
      identity
        ..role = UserRole.worker
        ..refreshDelay = const Duration(milliseconds: 200);
      gateway.initial = resolvedPush;
      await launch(tester);
      await settleRestore(tester);
      expect(location(), Routes.crew);
      expect(find.byType(CrewHomeScreen), findsOneWidget);
    });

    testWidgets('no notification: restore lands on the role home as before', (tester) async {
      store.refreshToken = 'rt-stored';
      identity.refreshDelay = const Duration(milliseconds: 200);
      await launch(tester);
      await settleRestore(tester);
      expect(location(), Routes.home);
    });
  });

  group('foreground TICKET_RESOLVED (R5)', () {
    testWidgets('toast "CP-… is fixed — please check" with Open → the ticket', (tester) async {
      store.refreshToken = 'rt-stored';
      await launch(tester);
      await settleRestore(tester);
      expect(location(), Routes.home);
      gateway.foreground.add(resolvedPush);
      await settleRestore(tester);
      expect(find.text('CP-7B1CDEAF is fixed — please check'), findsOneWidget);
      expect(location(), Routes.home, reason: 'a foreground push does not navigate by itself');
      await tester.tap(find.text('Open'));
      await settleRestore(tester);
      expect(location(), Routes.ticket(ticketA));
    });

    testWidgets('other foreground pushes show no ticket toast', (tester) async {
      store.refreshToken = 'rt-stored';
      await launch(tester);
      await settleRestore(tester);
      gateway.foreground.add({...resolvedPush, 'template': 'TICKET_UPDATED', 'status': 'CLOSED_VERIFIED'});
      await settleRestore(tester);
      expect(find.text('Open'), findsNothing);
    });
  });

  group('launchRedirect (pure)', () {
    const citizen = SessionState.signedIn(role: UserRole.citizen, kycStatus: KycStatus.verified, userId: 'u');

    test('offer holds only while restoring or signed out', () {
      final hold = LaunchRouteHold()..offer(citizen, '/tickets/x');
      expect(hold.route, isNull);
      hold.offer(const SessionState.restoring(), '/tickets/x');
      expect(hold.route, '/tickets/x');
    });

    test('restoring → /splash and the route stays held; ready → the route, once', () {
      final hold = LaunchRouteHold()..offer(const SessionState.restoring(), Routes.ticket(ticketA));
      expect(launchRedirect(hold, const SessionState.restoring(), Routes.splash, devKitEnabled: false), isNull);
      expect(hold.route, isNotNull);
      expect(launchRedirect(hold, citizen, Routes.splash, devKitEnabled: false), Routes.ticket(ticketA));
      expect(hold.route, isNull);
      expect(launchRedirect(hold, citizen, Routes.ticket(ticketA), devKitEnabled: false), isNull);
    });
  });
}
