import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  group('CpTheme', () {
    test('light theme maps semantic tokens', () {
      final t = CpTheme.light();
      expect(t.brightness, Brightness.light);
      expect(t.colorScheme.primary, CpSemanticLight.primary);
      expect(t.colorScheme.onPrimary, CpSemanticLight.onPrimary);
      expect(t.colorScheme.surface, CpSemanticLight.surface);
      expect(t.colorScheme.error, CpSemanticLight.danger);
      expect(t.scaffoldBackgroundColor, CpSemanticLight.bg);
      expect(t.extension<CpSemanticColors>()!.emergency, CpSemanticLight.emergency);
      expect(t.extension<CpStatusColors>()!.brightness, Brightness.light);
    });

    test('dark theme maps semantic tokens', () {
      final t = CpTheme.dark();
      expect(t.brightness, Brightness.dark);
      expect(t.colorScheme.primary, CpSemanticDark.primary);
      expect(t.colorScheme.onPrimary, CpSemanticDark.onPrimary);
      expect(t.scaffoldBackgroundColor, CpSemanticDark.bg);
      expect(t.extension<CpSemanticColors>()!.emergency, CpSemanticDark.emergency);
      expect(t.extension<CpStatusColors>()!.brightness, Brightness.dark);
    });

    test('type scale uses IBM Plex and token sizes', () {
      final t = CpTheme.light().textTheme;
      expect(t.bodyLarge!.fontFamily, CpFont.sans);
      expect(t.bodyLarge!.fontFamilyFallback, contains(CpFont.sansArabic));
      expect(t.bodyLarge!.fontSize, CpType.bodyLg.size);
      expect(t.headlineSmall!.fontSize, CpType.h1.size);
      expect(t.headlineSmall!.fontWeight, FontWeight.w600);
      expect(t.bodyLarge!.height! * CpType.bodyLg.size, closeTo(CpType.bodyLg.line, 0.001));
    });

    test('Arabic adds +4 to line height', () {
      final t = CpTheme.light(arabic: true).textTheme;
      expect(t.bodyLarge!.height! * CpType.bodyLg.size, closeTo(CpType.bodyLg.line + 4, 0.001));
    });

    test('tabular figures helper and mono style', () {
      final s = CpText.of(CpType.body).tabular;
      expect(s.fontFeatures!.single.feature, 'tnum');
      expect(CpText.mono().fontFamily, CpFont.mono);
    });
  });

  group('CpStatusColors', () {
    test('vocabulary size: 12 civic + 7 emergency + 4 receipt', () {
      int count(CpStatusKind k) => CpStatus.values.where((s) => s.kind == k).length;
      expect(count(CpStatusKind.civic), 12);
      expect(count(CpStatusKind.emergency), 7);
      expect(count(CpStatusKind.receipt), 4);
    });

    test('resolves light / dark pairs from tokens', () {
      expect(CpStatusColors.light.status(CpStatus.disputedEscalated).bg, CpStatusTicket.disputedEscalatedLight.bg);
      expect(CpStatusColors.dark.status(CpStatus.disputedEscalated).bg, CpStatusTicket.disputedEscalatedDark.bg);
      expect(CpStatusColors.dark.priority(CpPriority.p2).fg, CpStatusPriority.p2Dark.fg);
    });

    test('receipt states have their own dark pairs (tokens v1.1)', () {
      expect(CpStatusColors.dark.status(CpStatus.queued).bg, CpStatusReceipt.queuedDark.bg);
      expect(CpStatusColors.dark.status(CpStatus.accepted).fg, CpStatusReceipt.acceptedDark.fg);
      expect(CpStatusColors.dark.status(CpStatus.merged).bg, CpStatusReceipt.mergedDark.bg);
      expect(CpStatusColors.dark.status(CpStatus.failed).fg, CpStatusReceipt.failedDark.fg);
      for (final s in CpStatus.values.where((s) => s.kind == CpStatusKind.receipt)) {
        expect(identical(CpStatusColors.dark.status(s), CpStatusColors.light.status(s)), isFalse);
      }
    });
  });
}
