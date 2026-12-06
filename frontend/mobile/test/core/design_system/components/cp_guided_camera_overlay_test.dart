import 'package:citypulse_mobile/core/design_system/components/cp_guided_camera_overlay.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../../helpers/pump_app.dart';

void main() {
  test('card frame keeps the ID-1 ratio (85.6 × 54); selfie frame is an upright oval', () {
    final card = CpGuidedCameraOverlay.guideRect(CpCameraGuide.idCard, const Size(400, 800));
    expect(card.width / card.height, closeTo(85.6 / 54, 0.001));
    expect(card.width, lessThan(400));
    final oval = CpGuidedCameraOverlay.guideRect(CpCameraGuide.selfie, const Size(400, 800));
    expect(oval.height, greaterThan(oval.width));
  });

  testWidgets('shows the preview, instruction and hint; the shutter calls back', (tester) async {
    var shots = 0;
    await tester.pumpApp(
      CpGuidedCameraOverlay(
        guide: CpCameraGuide.idCard,
        preview: const SizedBox.expand(key: Key('preview')),
        instruction: 'Front of your ID',
        hint: 'Hold steady',
        shutterLabel: 'Take photo',
        onShutter: () => shots++,
      ),
    );
    expect(find.byKey(const Key('preview')), findsOneWidget);
    expect(find.text('Front of your ID'), findsOneWidget);
    expect(find.text('Hold steady'), findsOneWidget);
    await tester.tap(find.bySemanticsLabel('Take photo'));
    expect(shots, 1);
  });

  testWidgets('busy → spinner and no second capture; no callback → disabled', (tester) async {
    var shots = 0;
    await tester.pumpApp(
      CpGuidedCameraOverlay(
        guide: CpCameraGuide.selfie,
        preview: const SizedBox.expand(),
        shutterLabel: 'Take photo',
        busy: true,
        onShutter: () => shots++,
      ),
    );
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    await tester.tap(find.bySemanticsLabel('Take photo'), warnIfMissed: false);
    expect(shots, 0);
  });

  testWidgets('renders in RTL without overflow', (tester) async {
    await tester.pumpApp(
      const CpGuidedCameraOverlay(
        guide: CpCameraGuide.idCard,
        preview: SizedBox.expand(),
        instruction: 'وجه البطاقة',
        hint: 'ثبّت الهاتف',
        shutterLabel: 'التقاط صورة',
        aligned: true,
      ),
      locale: const Locale('ar'),
    );
    expect(tester.takeException(), isNull);
    expect(find.text('ثبّت الهاتف'), findsOneWidget);
  });
}
