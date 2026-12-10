import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_error_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/pump_app.dart';

void main() {
  group('CpErrorState', () {
    testWidgets('"Try again" only when retryable and a callback is given', (tester) async {
      var retries = 0;
      await tester.pumpApp(CpErrorState(title: 'Offline', help: 'Check your connection.', retryable: true, onRetry: () => retries++));
      expect(find.text('Offline'), findsOneWidget);
      expect(find.text('Check your connection.'), findsOneWidget);
      await tester.tap(find.widgetWithText(CpButton, 'Try again'));
      expect(retries, 1);
    });

    testWidgets('not retryable → no button', (tester) async {
      await tester.pumpApp(CpErrorState(title: 'Not allowed', onRetry: () {}));
      expect(find.byType(CpButton), findsNothing);
    });
  });

  group('CpToast', () {
    Future<BuildContext> host(WidgetTester tester) async {
      late BuildContext ctx;
      await tester.pumpApp(
        Builder(
          builder: (context) {
            ctx = context;
            return const SizedBox();
          },
        ),
      );
      return ctx;
    }

    testWidgets('shows the message for 4 s; a new toast replaces the current one', (tester) async {
      final ctx = await host(tester);
      CpToast.show(ctx, 'First');
      await tester.pumpAndSettle();
      CpToast.show(ctx, 'Second', tone: CpToastTone.error);
      await tester.pumpAndSettle();
      expect(find.text('First'), findsNothing);
      expect(find.text('Second'), findsOneWidget);

      await tester.pump(CpToast.duration);
      await tester.pumpAndSettle();
      expect(find.text('Second'), findsNothing);
    });

    testWidgets('an optional action (e.g. "Open") runs once and closes the toast', (tester) async {
      final ctx = await host(tester);
      var opened = 0;
      CpToast.show(ctx, 'CP-7B1CDEAF is fixed', actionLabel: 'Open', onAction: () => opened++);
      await tester.pumpAndSettle();
      expect(find.widgetWithText(SnackBarAction, 'Open'), findsOneWidget);
      await tester.tap(find.text('Open'));
      await tester.pumpAndSettle();
      expect(opened, 1);
      expect(find.text('CP-7B1CDEAF is fixed'), findsNothing);
    });

    testWidgets('without an action label there is no action (unchanged default)', (tester) async {
      final ctx = await host(tester);
      CpToast.show(ctx, 'Plain', onAction: () {});
      await tester.pumpAndSettle();
      expect(find.byType(SnackBarAction), findsNothing);
    });

    testWidgets('emergency toasts never auto-dismiss and offer Dismiss', (tester) async {
      final ctx = await host(tester);
      CpToast.show(ctx, 'Help is on the way.', tone: CpToastTone.emergency);
      await tester.pumpAndSettle();
      await tester.pump(const Duration(minutes: 5));
      expect(find.text('Help is on the way.'), findsOneWidget);
      await tester.tap(find.text('Dismiss'));
      await tester.pumpAndSettle();
      expect(find.text('Help is on the way.'), findsNothing);
    });
  });
}
