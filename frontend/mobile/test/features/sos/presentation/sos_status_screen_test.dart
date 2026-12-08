import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/features/sos/domain/call_session.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_ports.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

import '../sos_fakes.dart';
import '../sos_harness.dart';

const ValueKey<String> _sheet = ValueKey('call-sheet');

Future<SosHarness> _open(WidgetTester tester, {String status = 'RECEIVED', ActiveAlert? active}) async {
  final h = SosHarness();
  h.repo.defaultActive = active ?? activeFor(status);
  await h.pump(tester, initial: Routes.sosAlert(alertId));
  await tester.pump();
  return h;
}

ActiveAlert activeFor(String status) => active(status: status);

List<String> _types(SosHarness h) => [for (final f in h.sent) f['type'] as String];

List<int> _gpsSeqs(SosHarness h) => [
  for (final f in h.sent)
    if (f['type'] == 'gps')
      f['seq'] as int
    else if (f['type'] == 'gps_batch')
      for (final p in (f['points'] as List).cast<Map<String, dynamic>>()) p['seq'] as int,
];

/// Three seconds of tracking with a new fix.
Future<void> _tick(WidgetTester tester, SosHarness h) async {
  h.emitFix();
  await tester.pump(const Duration(seconds: 3));
}

void main() {
  group('tracking (R4)', () {
    testWidgets('auth is the first frame; nothing before ready; one gps per 3 s with ts in Z; service started', (tester) async {
      final h = await _open(tester);
      expect(h.sent.first, {'type': 'auth', 'token': 'access-token'});
      expect(h.socket.uri.toString(), 'ws://gateway.test/ws/emergency/$alertId/track');
      await _tick(tester, h);
      expect(_types(h), ['auth'], reason: 'no gps before ready');
      expect(find.byKey(const ValueKey('sos-tracking-reconnecting')), findsOneWidget);
      await h.serverReady(tester);
      // The point taken before ready goes out as a batch after ready.
      expect(_types(h), ['auth', 'gps_batch']);
      await _tick(tester, h);
      await _tick(tester, h);
      expect(_types(h), ['auth', 'gps_batch', 'gps', 'gps']);
      expect(_gpsSeqs(h), [1, 2, 3]);
      expect(h.sent.last['ts'], endsWith('Z'));
      expect(find.byKey(const ValueKey('sos-tracking-sharing')), findsOneWidget);
      expect(h.service.calls.first, 'start');
      await h.finish(tester);
    });

    testWidgets('ready.last_seq resumes after the server trail (re-attach)', (tester) async {
      final h = await _open(tester);
      await h.serverReady(tester, lastSeq: 41);
      await _tick(tester, h);
      expect(_gpsSeqs(h), [42]);
      await h.finish(tester);
    });

    testWidgets('reconnect: buffered points go as gps_batch after ready (seq > last_seq), then live points; acked points never resent', (
      tester,
    ) async {
      final h = await _open(tester);
      await h.serverReady(tester);
      for (var i = 0; i < 5; i++) {
        await _tick(tester, h);
      }
      await h.serverSends(tester, {'type': 'ack', 'seq': 5});
      await h.serverCloses(tester, 1013); // slow client: reconnect, never a logout
      await tester.pump();
      await tester.pump();
      expect(h.connections, hasLength(2));
      expect(find.byKey(const ValueKey('sos-tracking-reconnecting')), findsOneWidget);
      for (var i = 0; i < 3; i++) {
        await _tick(tester, h); // buffered: not ready yet
      }
      expect(_types(h), ['auth']);
      await h.serverReady(tester, lastSeq: 5);
      expect(_types(h), ['auth', 'gps_batch']);
      expect(_gpsSeqs(h), [6, 7, 8]);
      await _tick(tester, h);
      expect(_gpsSeqs(h), [6, 7, 8, 9]);
      expect(_gpsSeqs(h).toSet(), hasLength(_gpsSeqs(h).length), reason: 'no duplicate seq on one connection');
      await h.finish(tester);
    });

    testWidgets('status CLOSED + 4000 → final screen, tracking and the service stop', (tester) async {
      final h = await _open(tester, status: 'ON_SCENE');
      await h.serverReady(tester, status: 'ON_SCENE');
      await h.serverSends(tester, {'type': 'status', 'status': 'CLOSED', 'at': '2026-12-08T10:20:00Z'});
      await h.serverCloses(tester, 4000);
      await tester.pump();
      await tester.pump();
      expect(find.text('Your SOS is closed.'), findsOneWidget);
      expect(find.byKey(const ValueKey('sos-status-badge-CLOSED')), findsOneWidget);
      expect(find.byKey(const ValueKey('sos-tracking-stopped')), findsOneWidget);
      expect(h.service.calls, contains('stop'));
      final before = h.sent.length;
      await _tick(tester, h);
      expect(h.sent.length, before, reason: 'no gps after the final state');
      expect(h.connections, hasLength(1), reason: '4000 never reconnects');
      expect(find.byKey(const ValueKey('sos-cancel')), findsNothing);
      expect(find.byKey(const ValueKey('sos-voice-record')), findsNothing);
      await h.finish(tester);
    });

    testWidgets('4404 → GET /mine/active 204 → "This alert has ended", tracking stopped', (tester) async {
      final h = await _open(tester);
      h.repo.defaultActive = null;
      await h.serverCloses(tester, 4404);
      await tester.pump();
      await tester.pump();
      await tester.pump();
      expect(find.text('This alert has ended.'), findsOneWidget);
      expect(h.service.calls, contains('stop'));
      await h.finish(tester);
    });
  });

  group('status (R5)', () {
    for (final (status, cancel) in [('RECEIVED', true), ('ACKNOWLEDGED', true), ('DISPATCHED', false), ('ON_SCENE', false)]) {
      testWidgets('$status: badge, help line, cancel ${cancel ? 'shown' : 'hidden'}', (tester) async {
        final h = await _open(tester, status: status);
        expect(find.byKey(ValueKey('sos-status-badge-$status')), findsOneWidget);
        expect(find.text('Help is on the way. Keep this screen open.'), findsOneWidget);
        expect(find.byKey(const ValueKey('sos-cancel')), cancel ? findsOneWidget : findsNothing);
        await h.finish(tester);
      });
    }

    testWidgets('status frames update the timeline live', (tester) async {
      final h = await _open(tester);
      await h.serverReady(tester);
      await h.serverSends(tester, {'type': 'status', 'status': 'ACKNOWLEDGED', 'at': '2026-12-08T10:00:20Z'});
      expect(find.byKey(const ValueKey('sos-status-badge-ACKNOWLEDGED')), findsOneWidget);
      await h.serverSends(tester, {'type': 'status', 'status': 'DISPATCHED', 'at': '2026-12-08T10:01:00Z'});
      expect(find.byKey(const ValueKey('sos-status-badge-DISPATCHED')), findsOneWidget);
      expect(find.byKey(const ValueKey('sos-cancel')), findsNothing);
      await h.finish(tester);
    });

    testWidgets('cancel: confirm → POST cancel → Cancelled', (tester) async {
      final h = await _open(tester);
      await tester.tap(find.byKey(const ValueKey('sos-cancel')));
      await tester.pumpAndSettle();
      expect(find.text('Cancel this SOS?'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('sos-cancel-confirm')));
      await tester.pump();
      await tester.pump();
      expect(h.repo.cancelCalls, 1);
      expect(find.text('You cancelled this SOS.'), findsOneWidget);
      expect(h.service.calls, contains('stop'));
      await h.finish(tester);
    });

    testWidgets('cancel: "Keep SOS" sends nothing', (tester) async {
      final h = await _open(tester);
      await tester.tap(find.byKey(const ValueKey('sos-cancel')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('sos-cancel-keep')));
      await tester.pumpAndSettle();
      expect(h.repo.cancelCalls, 0);
      await h.finish(tester);
    });

    testWidgets('cancel 409 → refresh and hide the button', (tester) async {
      final h = await _open(tester);
      h.repo.cancelReplies.add(problem(409, SosProblemCodes.invalidTransition));
      final before = h.repo.activeCalls;
      await tester.tap(find.byKey(const ValueKey('sos-cancel')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('sos-cancel-confirm')));
      await tester.pump();
      await tester.pump();
      expect(find.byKey(const ValueKey('sos-cancel')), findsNothing);
      expect(find.byKey(const ValueKey('sos-cancel-refused')), findsOneWidget);
      expect(h.repo.activeCalls, greaterThan(before));
      await h.finish(tester);
    });

    testWidgets('direct-dial numbers stay reachable from the app bar', (tester) async {
      final h = await _open(tester);
      await tester.tap(find.byKey(const ValueKey('direct-dial-open')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('direct-dial-180')));
      expect(h.dialed, ['180']);
      await h.finish(tester);
    });

    for (final locale in [const Locale('en'), const Locale('ar')]) {
      testWidgets('back arrow points back in ${locale.languageCode} (Phosphor mirrors arrowLeft itself in RTL)', (tester) async {
        final h = SosHarness();
        h.repo.defaultActive = activeFor('RECEIVED');
        await h.pump(tester, initial: Routes.sosAlert(alertId), locale: locale);
        final back = find.descendant(of: find.byKey(const ValueKey('sos-status-back')), matching: find.byType(Icon));
        expect(tester.widget<Icon>(back).icon, PhosphorIcons.arrowLeft);
        await h.finish(tester);
      });
    }

    testWidgets('back goes home, not to /sos', (tester) async {
      final h = await _open(tester);
      await tester.tap(find.byKey(const ValueKey('sos-status-back')));
      await tester.pumpAndSettle();
      expect(h.location, Routes.home);
      await h.finish(tester);
    });
  });

  group('voice note (R5)', () {
    testWidgets('record 10 s → audio-url → PUT → attach → "Voice note sent" (once)', (tester) async {
      final h = await _open(tester);
      await tester.tap(find.byKey(const ValueKey('sos-voice-record')));
      await tester.pump();
      expect(find.text('Recording… 10 s'), findsOneWidget);
      await tester.pump(const Duration(seconds: 10));
      await tester.pump();
      await tester.pump();
      expect(h.uploader.puts.single.headers, {'Content-Type': 'audio/mp4'});
      expect(h.repo.attachedKeys, ['sos/$alertId/audio.m4a']);
      expect(find.text('Voice note sent'), findsOneWidget);
      expect(find.byKey(const ValueKey('sos-voice-record')), findsNothing);
      await h.finish(tester);
    });

    testWidgets('failure → "Voice note not sent" + Try again, never blocking the screen', (tester) async {
      final h = await _open(tester);
      h.uploader.replies.add(const VoiceUploadFailed());
      await tester.tap(find.byKey(const ValueKey('sos-voice-record')));
      await tester.pump(const Duration(seconds: 11));
      await tester.pump();
      expect(find.text('Voice note not sent'), findsOneWidget);
      expect(find.byKey(const ValueKey('sos-cancel')), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('sos-voice-retry')));
      await tester.pump();
      await tester.pump();
      expect(find.text('Voice note sent'), findsOneWidget);
      expect(h.recorder.starts, 1);
      await h.finish(tester);
    });
  });

  group('incoming call (R6)', () {
    Map<String, dynamic> incoming() => {
      'type': 'call.incoming',
      'call_id': callId,
      'emergency_id': alertId,
      'ice_servers': [
        {'urls': 'stun:stun.l.google.com:19302'},
      ],
    };

    Future<SosHarness> ringing(WidgetTester tester) async {
      final h = await _open(tester, status: 'ACKNOWLEDGED');
      await h.serverReady(tester, status: 'ACKNOWLEDGED');
      await h.serverSends(tester, incoming());
      return h;
    }

    for (final away in [Routes.home, Routes.sos]) {
      testWidgets('call.incoming while on $away → opens the status screen with the sheet', (tester) async {
        final h = SosHarness();
        h.repo.defaultActive = activeFor('ACKNOWLEDGED');
        await h.pump(tester, initial: Routes.sosAlert(alertId));
        await h.serverReady(tester, status: 'ACKNOWLEDGED');
        // The SOS screen's own re-attach check fails (stays on /sos).
        h.repo.activeReplies.add(problem(503, SosProblemCodes.unavailable));
        h.router.go(away);
        await tester.pumpAndSettle();
        expect(find.byKey(const ValueKey('sos-status')), findsNothing);
        await h.serverSends(tester, incoming());
        await tester.pumpAndSettle();
        expect(h.location, Routes.sosAlert(alertId));
        expect(find.byKey(_sheet), findsOneWidget);
        expect(h.ringer.ringing, isTrue);
        await h.finish(tester);
      });
    }

    testWidgets('call.incoming on the status screen → no navigation, the sheet shows', (tester) async {
      final h = await ringing(tester);
      expect(h.location, Routes.sosAlert(alertId));
      expect(find.byKey(_sheet), findsOneWidget);
      await h.finish(tester);
    });

    testWidgets('call.incoming → sheet over the status screen, vibrating', (tester) async {
      final h = await ringing(tester);
      expect(find.byKey(_sheet), findsOneWidget);
      expect(find.text('Dispatcher calling'), findsOneWidget);
      expect(h.ringer.ringing, isTrue);
      expect(tester.getSize(find.byKey(const ValueKey('call-answer'))).height, greaterThanOrEqualTo(64));
      await h.finish(tester);
    });

    testWidgets('offer before Answer kept → Answer → call.answer; connected → call.connected once; Hang up', (tester) async {
      final h = await ringing(tester);
      await h.serverSends(tester, {'type': 'call.offer', 'call_id': callId, 'sdp': 'v=0 offer'});
      await h.serverSends(tester, {
        'type': 'call.ice',
        'call_id': callId,
        'candidate': {'candidate': 'candidate:1', 'sdpMid': '0', 'sdpMLineIndex': 0},
      });
      await tester.tap(find.byKey(const ValueKey('call-answer')));
      await tester.pump();
      await tester.pump();
      expect(h.ringer.ringing, isFalse, reason: 'Answer stops the ringing');
      final peer = h.peers.single;
      expect(peer.log, ['open', 'answer', 'ice']);
      expect(h.sent.last, {'type': 'call.answer', 'call_id': callId, 'sdp': 'v=0 answer'});
      peer.onState!(CallPeerState.connected);
      await tester.pump();
      peer.onState!(CallPeerState.connected);
      await tester.pump();
      expect(_types(h).where((t) => t == 'call.connected'), hasLength(1));
      expect(find.byKey(const ValueKey('call-timer')), findsOneWidget);
      expect(find.byKey(const ValueKey('call-mute')), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('call-hangup')));
      await tester.pump();
      await tester.pump();
      expect(h.sent.last, {'type': 'call.hangup', 'call_id': callId});
      expect(peer.closed, isTrue);
      expect(find.byKey(_sheet), findsNothing);
      await h.finish(tester);
    });

    testWidgets('Decline → call.reject, ringing stops, sheet closes, mic never opened', (tester) async {
      final h = await ringing(tester);
      await tester.tap(find.byKey(const ValueKey('call-decline')));
      await tester.pump();
      expect(h.sent.last, {'type': 'call.reject', 'call_id': callId});
      expect(h.ringer.ringing, isFalse);
      expect(h.peers, isEmpty);
      expect(find.byKey(_sheet), findsNothing);
      await h.finish(tester);
    });

    testWidgets('server call.hangup (NO_ANSWER) → ringing stops, sheet closes', (tester) async {
      final h = await ringing(tester);
      await h.serverSends(tester, {'type': 'call.hangup', 'call_id': callId, 'reason': 'NO_ANSWER'});
      expect(h.ringer.ringing, isFalse);
      expect(find.byKey(_sheet), findsNothing);
      await h.finish(tester);
    });

    testWidgets('socket 4000 while ringing → ringing stops, sheet closes', (tester) async {
      final h = await ringing(tester);
      await h.serverSends(tester, {'type': 'status', 'status': 'CLOSED', 'at': '2026-12-08T10:20:00Z'});
      await h.serverCloses(tester, 4000);
      await tester.pump();
      await tester.pump();
      expect(h.ringer.ringing, isFalse);
      expect(find.byKey(_sheet), findsNothing);
      await h.finish(tester);
    });

    testWidgets('an incoming call stops a voice note recording (the mic is needed)', (tester) async {
      final h = await _open(tester);
      await h.serverReady(tester);
      await tester.tap(find.byKey(const ValueKey('sos-voice-record')));
      await tester.pump(const Duration(seconds: 2));
      await h.serverSends(tester, incoming());
      expect(h.recorder.cancels, 1);
      expect(find.byKey(_sheet), findsOneWidget);
      await tester.pump(const Duration(seconds: 10));
      expect(h.repo.audioUrlCalls, 0);
      await h.finish(tester);
    });
  });
}
