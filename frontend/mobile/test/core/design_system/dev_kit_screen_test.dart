import 'package:citypulse_mobile/core/design_system/components/cp_branch_tag.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_error_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_map_pin.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_panic_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_priority_chip.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/dev_kit/dev_kit_screen.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../helpers/pump_app.dart';

void main() {
  for (final b in Brightness.values) {
    testWidgets('dev kit shows every Cp widget (${b.name})', (tester) async {
      await tester.binding.setSurfaceSize(const Size(412, 4000));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      await tester.pumpApp(const DevKitScreen(showMap: false), brightness: b);

      expect(find.byType(CpButton), findsWidgets);
      expect(find.byType(CpStatusBadge), findsNWidgets(CpStatus.values.length));
      expect(find.byType(CpPriorityChip), findsNWidgets(CpPriority.values.length));
      expect(find.byType(CpBranchTag), findsNWidgets(CpBranchKind.values.length));
      expect(find.byType(CpMapPin), findsWidgets);
      expect(find.byType(CpSosBar), findsOneWidget);
      expect(find.byType(CpPanicButton), findsOneWidget);
      expect(find.byType(CpEmptyState), findsOneWidget);
      expect(find.byType(CpErrorState), findsOneWidget);
      expect(find.text('emergency'), findsOneWidget); // one CpToast trigger per tone
    });
  }
}
