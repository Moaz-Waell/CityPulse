import 'dart:typed_data';

import 'package:citypulse_mobile/core/design_system/components/cp_photo_capture_tile.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_receipt_tracker.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../../features/onboarding/kyc/kyc_fakes.dart';
import '../../../helpers/pump_app.dart';

void main() {
  group('CpPhotoCaptureTile', () {
    testWidgets('empty slot: camera icon, tap → onTap, semantics "Add photo n"', (tester) async {
      var taps = 0;
      await tester.pumpApp(CpPhotoCaptureTile(index: 1, onTap: () => taps++));
      expect(find.bySemanticsLabel('Add photo 2'), findsOneWidget);
      await tester.tap(find.byKey(const Key('photoTile.empty.1')));
      expect(taps, 1);
    });

    testWidgets('filled slot: thumbnail + remove', (tester) async {
      var removed = 0;
      await tester.pumpApp(CpPhotoCaptureTile(index: 0, image: Uint8List.fromList(Fixtures.png), onRemove: () => removed++));
      expect(find.byKey(const Key('photoTile.image.0')), findsOneWidget);
      await tester.tap(find.byKey(const Key('photoTile.remove.0')));
      expect(removed, 1);
    });

    testWidgets('completion variant: "In-app camera only" + GPS accuracy (for P5-03)', (tester) async {
      await tester.pumpApp(const CpPhotoCaptureTile(index: 0, cameraOnly: true, gpsAccuracyM: 7.6));
      expect(find.text('In-app camera only'), findsOneWidget);
      expect(find.text('GPS ± 8 m'), findsOneWidget);
    });
  });

  group('CpReceiptTracker', () {
    const id = '8ef9f280-0000-4000-8000-0000000000c1';
    final labels = {
      CpStatus.queued: 'Sending…',
      CpStatus.accepted: 'Received',
      CpStatus.merged: 'Added as upvote',
      CpStatus.failed: 'Not sent',
    };
    for (final MapEntry(key: status, value: label) in labels.entries) {
      testWidgets('${status.name} → "$label" (DESIGN_SYSTEM §3.1) + receipt id in mono', (tester) async {
        await tester.pumpApp(CpReceiptTracker(status: status, receiptId: id));
        expect(find.text(label), findsOneWidget);
        expect(find.byIcon(status.icon), findsWidgets);
        final idText = tester.widget<SelectableText>(find.byKey(const Key('receipt.id')));
        expect(idText.data, id);
        expect(idText.style?.fontFamily, 'IBM Plex Mono');
      });
    }

    testWidgets('dark theme renders', (tester) async {
      await tester.pumpApp(
        const CpReceiptTracker(status: CpStatus.failed, receiptId: id),
        brightness: Brightness.dark,
      );
      expect(tester.takeException(), isNull);
    });
  });
}
