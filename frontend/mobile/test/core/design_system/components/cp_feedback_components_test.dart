import 'package:citypulse_mobile/core/design_system/components/cp_before_after.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_rating_stars.dart';

import 'dart:ui' show Tristate;

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/pump_app.dart';

Finder key(String k) => find.byKey(Key(k));

/// A phone-width scrollable host (the detail screen is a ListView).
Widget host(Widget child) => SingleChildScrollView(
  child: Align(
    alignment: AlignmentDirectional.topStart,
    child: SizedBox(width: 300, child: child),
  ),
);

void main() {
  group('CpRatingStars', () {
    Future<List<(String, int)>> pump(WidgetTester tester, {int? speed, int? quality, bool showErrors = false, bool enabled = true}) async {
      final taps = <(String, int)>[];
      await tester.pumpApp(
        CpRatingStars(
          speed: speed,
          quality: quality,
          showErrors: showErrors,
          enabled: enabled,
          onSpeed: (v) => taps.add(('speed', v)),
          onQuality: (v) => taps.add(('quality', v)),
        ),
      );
      return taps;
    }

    testWidgets('two rows with their labels under 1 and 5', (tester) async {
      await pump(tester);
      expect(find.text('Response speed'), findsOneWidget);
      expect(find.text('Repair quality'), findsOneWidget);
      for (final t in ['Very slow', 'Very fast', 'Very poor', 'Excellent']) {
        expect(find.text(t), findsOneWidget);
      }
    });

    testWidgets('stars are 40 dp in a 48 dp target; a tap reports 1–5 for its row', (tester) async {
      final taps = await pump(tester);
      final star = find.descendant(of: key('rating.speed'), matching: key('star.3'));
      expect(tester.getSize(star), const Size(48, 48));
      expect(tester.widget<Icon>(find.descendant(of: star, matching: find.byType(Icon))).size, 40);
      await tester.tap(star);
      await tester.tap(find.descendant(of: key('rating.quality'), matching: key('star.5')));
      expect(taps, [('speed', 3), ('quality', 5)]);
    });

    testWidgets('a11y: each star reads "N of 5 stars" and the chosen ones are selected', (tester) async {
      final handle = tester.ensureSemantics();
      await pump(tester, speed: 3);
      expect(find.bySemanticsLabel('3 of 5 stars'), findsNWidgets(2));
      final third = tester.getSemantics(find.descendant(of: key('rating.speed'), matching: key('star.3')));
      expect(third.flagsCollection.isSelected, Tristate.isTrue);
      final fourth = tester.getSemantics(find.descendant(of: key('rating.speed'), matching: key('star.4')));
      expect(fourth.flagsCollection.isSelected, isNot(Tristate.isTrue));
      handle.dispose();
    });

    testWidgets('both required: with showErrors each unset row says so', (tester) async {
      await pump(tester, showErrors: true);
      expect(find.text('Choose 1 to 5 stars'), findsNWidgets(2));
      await pump(tester, speed: 4, showErrors: true);
      expect(find.text('Choose 1 to 5 stars'), findsOneWidget);
      await pump(tester, speed: 4, quality: 2, showErrors: true);
      expect(find.text('Choose 1 to 5 stars'), findsNothing);
    });

    testWidgets('disabled while sending: taps do nothing', (tester) async {
      final taps = await pump(tester, enabled: false);
      await tester.tap(find.descendant(of: key('rating.speed'), matching: key('star.2')));
      expect(taps, isEmpty);
    });
  });

  group('CpBeforeAfter', () {
    testWidgets('before first; swipe shows after; captions carry the capture time', (tester) async {
      await tester.pumpApp(
        host(
          CpBeforeAfter(
            before: CpComparePhoto(takenAt: DateTime.utc(2026, 12, 1, 8)),
            after: CpComparePhoto(takenAt: DateTime.utc(2026, 12, 9, 10, 30)),
          ),
        ),
      );
      expect(find.textContaining('Before · Dec 1, 2026'), findsOneWidget);
      await tester.drag(key('beforeAfter.pages'), const Offset(-300, 0));
      await tester.pumpAndSettle();
      expect(find.textContaining('After · Dec 9, 2026'), findsOneWidget);
      await tester.tap(find.text('Before'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Before · Dec 1, 2026'), findsOneWidget);
    });

    testWidgets('a missing photo shows "Photo not available" (no broken image)', (tester) async {
      await tester.pumpApp(host(const CpBeforeAfter(before: CpComparePhoto(), after: CpComparePhoto())));
      expect(find.descendant(of: key('beforeAfter.before'), matching: find.text('Photo not available')), findsOneWidget);
      expect(find.byType(Image), findsNothing);
    });

    testWidgets('a broken photo URL → "Photo not available" + onImageError', (tester) async {
      var errors = 0;
      await tester.pumpApp(
        host(
          CpBeforeAfter(
            before: const CpComparePhoto(url: 'http://localhost:9000/media/x.jpg?X-Amz-Signature=sig'),
            after: const CpComparePhoto(),
            onImageError: () => errors++,
          ),
        ),
      );
      // Network images fail under flutter_test (HTTP 400), like an expired presigned URL.
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
      await tester.pumpAndSettle();
      expect(find.descendant(of: key('beforeAfter.before'), matching: key('beforeAfter.missing')), findsOneWidget);
      expect(errors, greaterThan(0));
    });

    testWidgets('a tap opens the photo full size; close returns', (tester) async {
      await tester.pumpApp(
        host(
          const CpBeforeAfter(
            before: CpComparePhoto(url: 'http://localhost:9000/media/x.jpg?X-Amz-Signature=sig'),
            after: CpComparePhoto(),
          ),
        ),
      );
      await tester.tap(key('beforeAfter.before'));
      await tester.pumpAndSettle();
      expect(key('beforeAfter.full'), findsOneWidget);
      await tester.tap(find.byTooltip('Close photo'));
      await tester.pumpAndSettle();
      expect(key('beforeAfter.full'), findsNothing);
    });

    test('toString never prints the presigned URL', () {
      expect(const CpComparePhoto(url: 'http://x/y?X-Amz-Signature=s').toString(), isNot(contains('http')));
    });
  });
}
