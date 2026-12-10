@Tags(['golden'])
library;

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../crew_fakes.dart';
import 'crew_harness.dart';

/// Local only (`flutter test --tags golden`). The mocked-fix screen is the
/// AC4 evidence where the emulator cannot report a mock provider.
void main() {
  Future<void> phone(WidgetTester tester) async {
    tester.view
      ..physicalSize = const Size(1080, 2280)
      ..devicePixelRatio = 3;
    addTearDown(tester.view.reset);
  }

  testWidgets('completion camera — mock location blocks the shutter', (tester) async {
    await phone(tester);
    final h = CrewHarness();
    h.repo.items = [order(ticketStatus: 'IN_PROGRESS')];
    await h.pump(tester, initial: Routes.crewCompletion(woA));
    h.positions.emit(fixAt(h.now, mocked: true));
    await settle(tester);
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('goldens/crew_completion_mocked.png'));
  });

  testWidgets('work-order list — Arabic', (tester) async {
    await phone(tester);
    final h = CrewHarness();
    h.positions.current = fixAt(h.now);
    h.repo.items = [order(), order(id: woB, ticketId: ticketB, ticketStatus: 'EN_ROUTE', distanceM: 1234, landmark: 'أمام المسجد')];
    await h.pump(tester, locale: const Locale('ar'));
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('goldens/crew_list_ar.png'));
  });
}
