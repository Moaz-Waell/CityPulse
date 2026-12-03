@Tags(['golden'])
library;

import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

import '../../../helpers/pump_app.dart';

// Goldens are platform-sensitive (font rasterisation). CI skips them with
// `flutter test --exclude-tags golden`; regenerate locally with
// `flutter test --update-goldens --tags golden`.

Widget _buttons() => Padding(
  padding: const EdgeInsets.all(CpSpace.s4),
  child: Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      for (final v in CpButtonVariant.values) ...[
        CpButton(label: 'Submit report', icon: PhosphorIconsRegular.paperPlaneTilt, variant: v, onPressed: () {}),
        const SizedBox(height: CpSpace.s2),
      ],
      CpButton(label: 'Delete draft', variant: CpButtonVariant.danger, filled: true, onPressed: () {}),
      const SizedBox(height: CpSpace.s2),
      const CpButton(label: 'Disabled', onPressed: null),
    ],
  ),
);

Widget _badges() => Padding(
  padding: const EdgeInsets.all(CpSpace.s4),
  child: Wrap(spacing: CpSpace.s2, runSpacing: CpSpace.s2, children: [for (final s in CpStatus.values) CpStatusBadge(s)]),
);

void main() {
  for (final b in Brightness.values) {
    testWidgets('CpButton golden (${b.name})', (tester) async {
      await tester.binding.setSurfaceSize(const Size(360, 520));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      await tester.pumpApp(_buttons(), brightness: b);
      await expectLater(find.byType(Scaffold), matchesGoldenFile('goldens/cp_button_${b.name}.png'));
    });

    testWidgets('CpStatusBadge golden (${b.name})', (tester) async {
      await tester.binding.setSurfaceSize(const Size(360, 400));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      await tester.pumpApp(_badges(), brightness: b);
      await expectLater(find.byType(Scaffold), matchesGoldenFile('goldens/cp_status_badge_${b.name}.png'));
    });
  }
}
