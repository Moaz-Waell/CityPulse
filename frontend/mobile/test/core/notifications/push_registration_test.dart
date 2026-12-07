import 'dart:async';

import 'package:citypulse_mobile/core/auth/session_api.dart';
import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/notifications/push_bootstrap.dart';
import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/core/notifications/push_registration.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../helpers/fake_http.dart';
import '../../helpers/fake_session.dart';

class FakePushGateway implements PushGateway {
  String? token = 'fcm-token-1';
  final refresh = StreamController<String>.broadcast();
  final foreground = StreamController<Map<String, dynamic>>.broadcast();
  final opened = StreamController<Map<String, dynamic>>.broadcast();
  Map<String, dynamic>? initial;
  int tokenCalls = 0;
  int permissionCalls = 0;

  @override
  Future<String?> getToken() async {
    tokenCalls++;
    return token;
  }

  @override
  Stream<String> get onTokenRefresh => refresh.stream;

  @override
  Stream<Map<String, dynamic>> get foregroundData => foreground.stream;

  @override
  Stream<Map<String, dynamic>> get openedData => opened.stream;

  @override
  Future<Map<String, dynamic>?> initialData() async => initial;

  @override
  Future<void> requestPermission() async => permissionCalls++;
}

void main() {
  late FakeIdentity identity;
  late FakePushGateway gateway;
  late List<String> logs;
  late DebugPrintCallback originalDebugPrint;

  setUp(() {
    identity = FakeIdentity(kyc: KycStatus.unverified);
    gateway = FakePushGateway();
    logs = [];
    originalDebugPrint = debugPrint;
    debugPrint = (message, {wrapWidth}) => logs.add(message ?? '');
  });
  tearDown(() => debugPrint = originalDebugPrint);

  SessionHarness harness({bool firebase = true, String? storedRefresh}) {
    final h = SessionHarness(
      identity: identity.handle,
      api: (r) => const FakeReply.noContent(),
      store: MemorySessionStore(refreshToken: storedRefresh),
      overrides: [
        pushAvailableProvider.overrideWithValue(firebase),
        if (firebase) pushGatewayProvider.overrideWithValue(gateway),
        pushPlatformProvider.overrideWithValue('ANDROID'),
        pushRetryDelaysProvider.overrideWithValue(const [Duration(milliseconds: 10)]),
      ],
    );
    // Point the ApiClient and the device-DELETE Dio at the fake API server.
    final apiClient = h.client;
    final devicesDio = h.container.read(pushDevicesDioProvider)
      ..httpClientAdapter = h.api
      ..options.baseUrl = testBaseUrl;
    expect((apiClient, devicesDio), isNotNull);
    h.container.read(pushRegistrationProvider);
    return h;
  }

  List<(String, String, Object?)> apiCalls(SessionHarness h) => [for (final r in h.api.requests) (r.method, r.path, r.data)];

  test('sign-in → FCM token → PUT /me/devices {fcm_token, platform} once', () async {
    final h = harness();
    await h.restore();
    await h.session.login(testPhone, testPassword);
    await pumpEventQueue();
    final put = h.api.requests.single;
    expect((put.method, put.path), ('PUT', '/api/identity/me/devices'));
    expect(put.data, {'fcm_token': 'fcm-token-1', 'platform': 'ANDROID'});

    // Another session change of the same user (e.g. kyc_status claim) → no new PUT.
    identity.kyc = KycStatus.verified;
    await h.session.refresh();
    await pumpEventQueue();
    expect(h.api.requests, hasLength(1));
  });

  test('sign-up through adoptSession (null → user id) → exactly one PUT', () async {
    final h = harness();
    await h.restore();
    await pumpEventQueue();
    expect(h.api.requests, isEmpty, reason: 'signed out: nothing to register');
    await h.session.adoptSession(
      accessToken: fakeJwt(kyc: KycStatus.unverified),
      refreshToken: 'rt-signup',
      user: const UserSummary(id: 'u-new', fullName: 'Nour Citizen', role: 'CITIZEN', kycStatus: 'UNVERIFIED'),
    );
    await pumpEventQueue();
    final put = h.api.requests.single;
    expect((put.method, put.path), ('PUT', '/api/identity/me/devices'));
    expect(put.data, {'fcm_token': 'fcm-token-1', 'platform': 'ANDROID'});
  });

  test('restore of a stored session also registers', () async {
    final h = harness(storedRefresh: 'rt-stored');
    await h.restore();
    await pumpEventQueue();
    expect(apiCalls(h).single.$2, '/api/identity/me/devices');
  });

  test('onTokenRefresh while signed in → PUT again with the new token', () async {
    final h = harness();
    await h.restore();
    await h.session.login(testPhone, testPassword);
    await pumpEventQueue();
    gateway.refresh.add('fcm-token-2');
    await pumpEventQueue();
    expect(apiCalls(h).map((c) => (c.$3! as Map)['fcm_token']), ['fcm-token-1', 'fcm-token-2']);
  });

  test('logout → DELETE /me/devices/{token} BEFORE the session is cleared and before /auth/logout', () async {
    final h = harness();
    await h.restore();
    await h.session.login(testPhone, testPassword);
    await pumpEventQueue();

    var clearsAtDelete = -1;
    String? authAtDelete;
    h.api.handler = (r) {
      if (r.method == 'DELETE') {
        clearsAtDelete = h.store.clears;
        authAtDelete = r.headers['Authorization'] as String?;
      }
      return const FakeReply.noContent();
    };
    await h.session.logout();

    final delete = h.api.requests.last;
    expect((delete.method, delete.path), ('DELETE', '/api/identity/me/devices/fcm-token-1'));
    expect(clearsAtDelete, 0, reason: 'session not cleared yet');
    expect(authAtDelete, 'Bearer ${identity.issued.last}', reason: 'access token still valid');
    expect(h.store.clears, 1);
    expect(h.state.loggedIn, isFalse);
    expect(identity.logoutCalls, 1);
  });

  group('registration while offline (live check, row 14)', () {
    test('a failed PUT (session restored offline) is retried until it succeeds', () async {
      final h = harness();
      await h.restore();
      var putTries = 0;
      h.api.handler = (r) {
        if (r.method == 'PUT') {
          putTries++;
          if (putTries < 3) return const FakeReply.offline();
        }
        return const FakeReply.noContent();
      };
      await h.session.login(testPhone, testPassword);
      await Future<void>.delayed(const Duration(milliseconds: 100));
      expect(putTries, 3);
      expect(logs.where((l) => l.contains('push: register failed')), hasLength(2));
      expect(logs.last, contains('push: device registered'));
    });

    test('sign-out after a PUT that never succeeded still sends the DELETE, before the session is cleared', () async {
      final h = harness();
      await h.restore();
      var clearsAtDelete = -1;
      h.api.handler = (r) {
        if (r.method == 'PUT') return const FakeReply.offline();
        if (r.method == 'DELETE') clearsAtDelete = h.store.clears;
        return const FakeReply.noContent();
      };
      await h.session.login(testPhone, testPassword);
      await pumpEventQueue();
      await h.session.logout();

      final deletes = [for (final r in h.api.requests.where((r) => r.method == 'DELETE')) r.path];
      expect(deletes, ['/api/identity/me/devices/fcm-token-1']);
      expect(clearsAtDelete, 0, reason: 'session not cleared yet');
      expect(identity.logoutCalls, 1);
    });

    test('no PUT retries once the user has signed out', () async {
      final h = harness();
      await h.restore();
      h.api.handler = (r) => r.method == 'PUT' ? const FakeReply.offline() : const FakeReply.noContent();
      await h.session.login(testPhone, testPassword);
      await pumpEventQueue();
      await h.session.logout();
      final putsAtLogout = h.api.requests.where((r) => r.method == 'PUT').length;
      await Future<void>.delayed(const Duration(milliseconds: 100));
      expect(h.api.requests.where((r) => r.method == 'PUT').length, putsAtLogout);
    });
  });

  test('a forced sign-out (refresh rejected) sends no DELETE', () async {
    final h = harness();
    await h.restore();
    await h.session.login(testPhone, testPassword);
    await pumpEventQueue();
    identity.refreshReply = FakeReply.problem(401, 'TOKEN_REVOKED');
    await h.session.refresh();
    await pumpEventQueue();
    expect(h.state.loggedIn, isFalse);
    expect(h.api.requests.where((r) => r.method == 'DELETE'), isEmpty);
  });

  test('DELETE failing or hanging never blocks sign-out', () async {
    final h = harness();
    await h.restore();
    await h.session.login(testPhone, testPassword);
    await pumpEventQueue();
    h.api.handler = (r) => const FakeReply.offline();
    await h.session.logout();
    expect(h.state.loggedIn, isFalse);
    expect(logs.join('\n'), contains('push: unregister failed (Problem)'));
  });

  test('no FCM token → no PUT', () async {
    gateway.token = null;
    final h = harness();
    await h.restore();
    await h.session.login(testPhone, testPassword);
    await pumpEventQueue();
    expect(h.api.requests, isEmpty);
  });

  test('without Firebase: no token call, no device calls at all', () async {
    final h = harness(firebase: false);
    expect(h.container.read(pushRegistrationProvider), isNull);
    await h.restore();
    await h.session.login(testPhone, testPassword);
    await h.session.logout();
    await pumpEventQueue();
    expect(h.api.requests, isEmpty);
    expect(gateway.tokenCalls, 0);
  });

  test('the FCM token and the phone number are never logged', () async {
    final h = harness();
    await h.restore();
    await h.session.login(testPhone, testPassword);
    await pumpEventQueue();
    await h.session.logout();
    final text = [...logs, ...h.logs].join('\n');
    expect(text, contains('push: device registered'));
    expect(text, isNot(contains('fcm-token')));
    expect(text, isNot(contains(testPhone)));
  });

  group('push messages', () {
    test('KYC templates become events; other templates are ignored', () {
      final verified = PushEvent.fromData({'template': 'KYC_VERIFIED', 'deep_link': 'citypulse://onboarding/kyc'}, opened: false);
      expect(verified?.template, PushTemplate.kycVerified);
      final rejected = PushEvent.fromData({'template': 'KYC_REJECTED', 'rejection_code': 'FACE_MISMATCH'}, opened: true);
      expect(rejected?.rejectionCode, 'FACE_MISMATCH');
      expect(rejected?.route, '/onboarding/kyc/status');
      expect(PushEvent.fromData({'template': 'TICKET_FIXED'}, opened: true), isNull);
      expect(PushEvent.fromData({}, opened: false), isNull);
    });

    test('a tapped KYC notification (also the launch one) yields the status route', () async {
      gateway.initial = {'template': 'KYC_VERIFIED', 'deep_link': 'citypulse://onboarding/kyc'};
      final h = harness();
      final routes = <String>[];
      h.container.listen(pushOpenedEventsProvider, (_, next) {
        if (next.value != null) routes.add(next.value!.route);
      });
      await pumpEventQueue();
      gateway
        ..foreground.add({'template': 'KYC_REJECTED'}) // foreground: no navigation
        ..opened.add({'template': 'KYC_REJECTED', 'rejection_code': 'ID_UNREADABLE'})
        ..opened.add({'template': 'SOS_UPDATE'});
      await pumpEventQueue();
      expect(routes, ['/onboarding/kyc/status', '/onboarding/kyc/status']);
    });
  });

  test('before-sign-out hooks run in order, with a 3 s cap each', () async {
    final h = SessionHarness(identity: identity.handle);
    await h.restore();
    await h.session.login(testPhone, testPassword);
    final order = <String>[];
    h.session.addBeforeSignOut(() async => order.add('a'));
    final remove = h.session.addBeforeSignOut(() async => order.add('removed'));
    h.session.addBeforeSignOut(() async => throw StateError('boom'));
    h.session.addBeforeSignOut(() async => order.add('c'));
    remove();
    await h.session.logout();
    expect(order, ['a', 'c']);
    expect(h.state.loggedIn, isFalse);
    expect(logs.join('\n'), contains('before-sign-out step failed (StateError)'));
  });

  testWidgets('a hook that hangs is cut off after 3 s and sign-out goes ahead', (tester) async {
    final h = SessionHarness(identity: identity.handle);
    await tester.runAsync(() async {
      await h.restore();
      await h.session.login(testPhone, testPassword);
    });
    h.session.addBeforeSignOut(() => Completer<void>().future);
    var done = false;
    unawaited(h.session.logout().then((_) => done = true));
    await tester.pump(const Duration(seconds: 2));
    expect(done, isFalse);
    await tester.pump(const Duration(seconds: 2));
    await tester.runAsync(pumpEventQueue);
    expect(done, isTrue);
    expect(h.state.loggedIn, isFalse);
    expect(logs.join('\n'), contains('before-sign-out step failed (TimeoutException)'));
    debugPrint = originalDebugPrint; // widget tests check foundation vars before tearDown
  });
}
