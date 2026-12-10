import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/controllers/feedback_controllers.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/screens/dispute_screen.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/screens/my_tickets_screen.dart';
import 'package:citypulse_mobile/features/my_tickets/presentation/screens/ticket_detail_screen.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../helpers/fake_http.dart';
import '../civic_report/civic_fakes.dart';
import '../onboarding/onboarding_test_app.dart' show settle;

export '../civic_report/civic_fakes.dart' show citizenSub, ticketA, ticketB;
export '../onboarding/onboarding_test_app.dart' show settle;

Finder key(String k) => find.byKey(Key(k));

/// [FakeCivicApi] + the P5-02 Feedback endpoints, answering with the exact
/// shapes of the P5-02 report §10. The ticket detail is RESOLVED with an
/// `INITIAL` and a `COMPLETION` photo unless [detailStatus] / [source] say otherwise.
class FeedbackFakeApi extends FakeCivicApi {
  String detailStatus = 'RESOLVED';
  String source = 'REPORTER';
  bool withCompletion = true;

  final List<FakeReply> confirmReplies = [];
  final List<FakeReply> disputeReplies = [];
  final List<Map<String, dynamic>> confirmBodies = [];
  final List<Map<String, dynamic>> disputeBodies = [];
  final List<Map<String, dynamic>> uploadUrlBodies = [];

  static Map<String, Object?> photo(String id, String type, String created, {String? captured}) => {
    'id': id,
    'media_type': type,
    'url': 'http://localhost:9000/media/civic-media/uploads/$citizenSub/$id.jpg?X-Amz-Signature=sig',
    'expires_at': '2026-12-10T14:02:43Z',
    'captured_at': captured,
    'created_at': created,
  };

  Map<String, Object?> feedbackDetail(String id, {String? status}) => {
    ...FakeCivicApi.detailJson(id, photos: 0),
    'status': status ?? detailStatus,
    'source': source,
    'resolved_at': '2026-12-09T10:31:00Z',
    'photos': [
      photo('i1', 'INITIAL', '2026-12-01T08:00:00Z'),
      if (withCompletion) photo('c1', 'COMPLETION', '2026-12-09T10:31:00Z', captured: '2026-12-09T10:30:00Z'),
    ],
  };

  static Map<String, Object?> disputeOut(String ticketId) => {
    'id': '8483deb1-13b7-40e0-a3f5-0517bc8312a4',
    'ticket_id': ticketId,
    'work_order_id': '7d7e2a41-0822-48a3-b71f-4e98889d3213',
    'status': 'OPEN',
    'reason': 'The hole is back after one day',
    'created_at': '2026-12-10T13:47:43.302867Z',
    'decided_at': null,
    'decision_reason': null,
  };

  FakeReply? _take(List<FakeReply> l) => l.isEmpty ? null : l.removeAt(0);

  @override
  FakeReply handle(RequestOptions r) {
    final path = r.path;
    if (path.endsWith('/confirmation') && r.method == 'POST') {
      requests.add(r);
      confirmBodies.add(Map<String, dynamic>.of(r.data as Map<String, dynamic>));
      final id = path.split('/')[4];
      return _take(confirmReplies) ?? FakeReply.json(201, feedbackDetail(id, status: 'CLOSED_VERIFIED'));
    }
    if (path.endsWith('/disputes') && r.method == 'POST') {
      requests.add(r);
      disputeBodies.add(Map<String, dynamic>.of(r.data as Map<String, dynamic>));
      return _take(disputeReplies) ?? FakeReply.json(201, disputeOut(path.split('/')[4]));
    }
    if (path == '/api/civic/media/upload-urls') uploadUrlBodies.add(Map<String, dynamic>.of(r.data as Map<String, dynamic>));
    if (path.startsWith('/api/civic/tickets/') &&
        r.method == 'GET' &&
        path.split('/').length == 5 &&
        !path.endsWith('/mine') &&
        !path.endsWith('/nearby')) {
      if (detailReplies.isEmpty) {
        requests.add(r);
        detailCalls++;
        return FakeReply.json(200, feedbackDetail(path.split('/').last));
      }
    }
    return super.handle(r);
  }

  int count(String suffix, {String method = 'POST'}) => requests.where((r) => r.method == method && r.path.endsWith(suffix)).length;
}

/// The ticket routes (list → detail → dispute) over [FeedbackFakeApi].
class FeedbackHarness {
  new() : civic = CivicHarness(api: FeedbackFakeApi());

  final CivicHarness civic;
  final List<Duration> sleeps = [];

  FeedbackFakeApi get api => civic.api as FeedbackFakeApi;
  late ProviderContainer container;
  late GoRouter router;

  Future<void> pump(WidgetTester tester, {String? initial, Locale locale = const Locale('en')}) async {
    tester.view
      ..physicalSize = const Size(1080, 2400)
      ..devicePixelRatio = 2.5;
    addTearDown(tester.view.reset);
    addTearDown(civic.pushes.close);
    container = ProviderContainer(overrides: [...civic.overrides(), feedbackSleepProvider.overrideWithValue((d) async => sleeps.add(d))]);
    addTearDown(container.dispose);
    router = GoRouter(
      initialLocation: initial ?? Routes.ticket(ticketA),
      routes: [
        GoRoute(
          path: Routes.home,
          builder: (context, state) => const Scaffold(body: Text('HOME')),
        ),
        GoRoute(
          path: Routes.sos,
          builder: (context, state) => const Scaffold(body: Text('SOS')),
        ),
        GoRoute(
          path: Routes.tickets,
          builder: (context, state) => const MyTicketsScreen(),
          routes: [
            GoRoute(
              path: ':ticketId',
              builder: (context, state) => TicketDetailScreen(ticketId: state.pathParameters['ticketId']!),
              routes: [
                GoRoute(
                  path: 'dispute',
                  builder: (context, state) => DisputeScreen(ticketId: state.pathParameters['ticketId']!),
                ),
              ],
            ),
          ],
        ),
      ],
    );
    addTearDown(router.dispose);
    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp.router(
          routerConfig: router,
          theme: CpTheme.light(arabic: locale.languageCode == 'ar'),
          locale: locale,
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: const [AppLocalizations.delegate, ...GlobalMaterialLocalizations.delegates],
        ),
      ),
    );
    await settle(tester);
  }

  String get location => router.state.uri.toString();
}
