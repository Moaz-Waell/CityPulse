import 'dart:async';

import 'package:citypulse_mobile/core/notifications/push_messages.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/presentation/kyc_routes.dart';
import 'package:flutter_test/flutter_test.dart';

import '../kyc_test_app.dart';

/// P7-05 R4 (architecture §20.10 #2): the KYC status screen shows its toast
/// only for KYC pushes, so no other template (today's or a future one) can
/// reach it.
void main() {
  const verified = 'Your identity is verified.';
  const rejected = 'Your identity check needs attention.';

  Future<StreamController<PushEvent>> open(WidgetTester tester) async {
    final pushes = StreamController<PushEvent>.broadcast();
    addTearDown(pushes.close);
    final app = KycTestApp()..extraOverrides = [pushEventsProvider.overrideWith((ref) => pushes.stream)];
    await app.pump(tester, KycRoutes.status);
    await tester.pump();
    return pushes;
  }

  Future<void> send(WidgetTester tester, StreamController<PushEvent> pushes, PushEvent event) async {
    pushes.add(event);
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));
  }

  for (final template in PushTemplate.values.where((t) => !PushEvent(template: t, opened: false).isKyc)) {
    testWidgets('${template.wire} in the foreground → no KYC toast', (tester) async {
      final pushes = await open(tester);
      await send(tester, pushes, PushEvent(template: template, opened: false));
      expect(find.text(verified), findsNothing);
      expect(find.text(rejected), findsNothing);
    });
  }

  testWidgets('KYC_VERIFIED in the foreground → "verified" toast', (tester) async {
    final pushes = await open(tester);
    await send(tester, pushes, const PushEvent(template: PushTemplate.kycVerified, opened: false));
    expect(find.text(verified), findsOneWidget);
  });

  testWidgets('KYC_REJECTED in the foreground → "needs attention" toast', (tester) async {
    final pushes = await open(tester);
    await send(tester, pushes, const PushEvent(template: PushTemplate.kycRejected, opened: false, rejectionCode: 'ID_UNREADABLE'));
    expect(find.text(rejected), findsOneWidget);
  });

  testWidgets('a tapped (opened) KYC push → no toast (the tap already opened this screen)', (tester) async {
    final pushes = await open(tester);
    await send(tester, pushes, const PushEvent(template: PushTemplate.kycVerified, opened: true));
    expect(find.text(verified), findsNothing);
  });
}
