import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:material_ui/material_ui.dart';

/// Semantic colours that `ColorScheme` has no slot for (DESIGN_SYSTEM §2.2).
/// Values come only from `tokens.g.dart`.
@immutable
class CpSemanticColors extends ThemeExtension<CpSemanticColors> {
  const new({
    required this.bg,
    required this.surface,
    required this.surfaceRaised,
    required this.surfaceSunken,
    required this.border,
    required this.borderStrong,
    required this.text,
    required this.textMuted,
    required this.textInverse,
    required this.primary,
    required this.onPrimary,
    required this.primarySubtle,
    required this.emergency,
    required this.emergencyHover,
    required this.onEmergency,
    required this.emergencySubtle,
    required this.danger,
    required this.success,
    required this.warning,
    required this.info,
    required this.focusRing,
  });

  static const light = CpSemanticColors(
    bg: CpSemanticLight.bg,
    surface: CpSemanticLight.surface,
    surfaceRaised: CpSemanticLight.surfaceRaised,
    surfaceSunken: CpSemanticLight.surfaceSunken,
    border: CpSemanticLight.border,
    borderStrong: CpSemanticLight.borderStrong,
    text: CpSemanticLight.text,
    textMuted: CpSemanticLight.textMuted,
    textInverse: CpSemanticLight.textInverse,
    primary: CpSemanticLight.primary,
    onPrimary: CpSemanticLight.onPrimary,
    primarySubtle: CpSemanticLight.primarySubtle,
    emergency: CpSemanticLight.emergency,
    emergencyHover: CpSemanticLight.emergencyHover,
    onEmergency: CpSemanticLight.onEmergency,
    emergencySubtle: CpSemanticLight.emergencySubtle,
    danger: CpSemanticLight.danger,
    success: CpSemanticLight.success,
    warning: CpSemanticLight.warning,
    info: CpSemanticLight.info,
    focusRing: CpSemanticLight.focusRing,
  );

  static const dark = CpSemanticColors(
    bg: CpSemanticDark.bg,
    surface: CpSemanticDark.surface,
    surfaceRaised: CpSemanticDark.surfaceRaised,
    surfaceSunken: CpSemanticDark.surfaceSunken,
    border: CpSemanticDark.border,
    borderStrong: CpSemanticDark.borderStrong,
    text: CpSemanticDark.text,
    textMuted: CpSemanticDark.textMuted,
    textInverse: CpSemanticDark.textInverse,
    primary: CpSemanticDark.primary,
    onPrimary: CpSemanticDark.onPrimary,
    primarySubtle: CpSemanticDark.primarySubtle,
    emergency: CpSemanticDark.emergency,
    emergencyHover: CpSemanticDark.emergencyHover,
    onEmergency: CpSemanticDark.onEmergency,
    emergencySubtle: CpSemanticDark.emergencySubtle,
    danger: CpSemanticDark.danger,
    success: CpSemanticDark.success,
    warning: CpSemanticDark.warning,
    info: CpSemanticDark.info,
    focusRing: CpSemanticDark.focusRing,
  );

  final Color bg;
  final Color surface;
  final Color surfaceRaised;
  final Color surfaceSunken;
  final Color border;
  final Color borderStrong;
  final Color text;
  final Color textMuted;
  final Color textInverse;
  final Color primary;
  final Color onPrimary;
  final Color primarySubtle;
  final Color emergency;
  final Color emergencyHover;
  final Color onEmergency;
  final Color emergencySubtle;
  final Color danger;
  final Color success;
  final Color warning;
  final Color info;
  final Color focusRing;

  static CpSemanticColors of(BuildContext context) => Theme.of(context).extension<CpSemanticColors>() ?? light;

  // Token sets are fixed per brightness; copyWith/lerp switch whole sets.
  @override
  CpSemanticColors copyWith() => this;

  @override
  CpSemanticColors lerp(CpSemanticColors? other, double t) => t < 0.5 || other == null ? this : other;
}

/// Text styles built from `CpType` (DESIGN_SYSTEM §4).
abstract final class CpText {
  /// Arabic adds +4 to line height (DESIGN_SYSTEM §4).
  static TextStyle of(CpTypeSpec spec, {bool arabic = false, String family = CpFont.sans}) => TextStyle(
    fontFamily: family,
    fontFamilyFallback: const [CpFont.sansArabic],
    fontSize: spec.size,
    height: (spec.line + (arabic ? CpType.arabicLineHeightExtra : 0)) / spec.size,
    fontWeight: weight(spec.weight),
    letterSpacing: spec.tracking,
  );

  /// IBM Plex Mono — IDs, coordinates, timestamps.
  static TextStyle mono({bool arabic = false}) => of(CpType.mono, arabic: arabic, family: CpFont.mono);

  static FontWeight weight(int value) => FontWeight.values[(value ~/ 100).clamp(1, 9) - 1];
}

/// Tabular figures for every number that updates (timers, counts, coordinates).
extension CpTabularFigures on TextStyle {
  TextStyle get tabular => copyWith(fontFeatures: const [FontFeature.tabularFigures()]);
}

/// Light / dark `ThemeData` built only from `tokens.g.dart`.
abstract final class CpTheme {
  static ThemeData light({bool arabic = false}) => _build(Brightness.light, CpSemanticColors.light, CpStatusColors.light, arabic);

  static ThemeData dark({bool arabic = false}) => _build(Brightness.dark, CpSemanticColors.dark, CpStatusColors.dark, arabic);

  static ThemeData _build(Brightness brightness, CpSemanticColors c, CpStatusColors status, bool arabic) {
    TextStyle t(CpTypeSpec spec, Color color) => CpText.of(spec, arabic: arabic).copyWith(color: color);

    final textTheme = TextTheme(
      displayLarge: t(CpType.display, c.text),
      displayMedium: t(CpType.display, c.text),
      displaySmall: t(CpType.display, c.text),
      headlineLarge: t(CpType.h1, c.text),
      headlineMedium: t(CpType.h1, c.text),
      headlineSmall: t(CpType.h1, c.text),
      titleLarge: t(CpType.h2, c.text),
      titleMedium: t(CpType.h3, c.text),
      titleSmall: t(CpType.h3, c.text),
      bodyLarge: t(CpType.bodyLg, c.text),
      bodyMedium: t(CpType.body, c.text),
      bodySmall: t(CpType.caption, c.textMuted),
      labelLarge: t(CpType.label, c.text),
      labelMedium: t(CpType.label, c.text),
      labelSmall: t(CpType.caption, c.textMuted),
    );

    final scheme = ColorScheme(
      brightness: brightness,
      primary: c.primary,
      onPrimary: c.onPrimary,
      primaryContainer: c.primarySubtle,
      onPrimaryContainer: c.text,
      secondary: c.primary,
      onSecondary: c.onPrimary,
      error: c.danger,
      onError: c.textInverse,
      errorContainer: c.emergencySubtle,
      onErrorContainer: c.text,
      surface: c.surface,
      onSurface: c.text,
      onSurfaceVariant: c.textMuted,
      surfaceContainerLowest: c.surface,
      surfaceContainerLow: c.surface,
      surfaceContainer: c.surface,
      surfaceContainerHigh: c.surfaceRaised,
      surfaceContainerHighest: c.surfaceSunken,
      outline: c.borderStrong,
      outlineVariant: c.border,
      surfaceTint: c.surface,
      inverseSurface: c.text,
      onInverseSurface: c.bg,
      shadow: CpPalette.ink950,
      scrim: CpPalette.ink950,
    );

    final borderRadius = BorderRadius.circular(CpRadius.sm);

    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: scheme,
      scaffoldBackgroundColor: c.bg,
      canvasColor: c.bg,
      fontFamily: CpFont.sans,
      fontFamilyFallback: const [CpFont.sansArabic],
      textTheme: textTheme,
      dividerColor: c.border,
      dividerTheme: DividerThemeData(color: c.border, thickness: 1, space: 1),
      // Calm under pressure: no ink splash ripples (DESIGN_SYSTEM §1).
      splashFactory: NoSplash.splashFactory,
      materialTapTargetSize: MaterialTapTargetSize.padded,
      appBarTheme: AppBarTheme(
        backgroundColor: c.surface,
        foregroundColor: c.text,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleTextStyle: t(CpType.h3, c.text),
        shape: Border(bottom: BorderSide(color: c.border)),
      ),
      cardTheme: CardThemeData(
        color: c.surface,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(CpRadius.md),
          side: BorderSide(color: c.border),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: c.surfaceSunken,
        border: OutlineInputBorder(
          borderRadius: borderRadius,
          borderSide: BorderSide(color: c.borderStrong),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: borderRadius,
          borderSide: BorderSide(color: c.borderStrong),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: borderRadius,
          borderSide: BorderSide(color: c.focusRing, width: 2),
        ),
        errorStyle: t(CpType.caption, c.danger),
      ),
      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.selected) ? c.onPrimary : c.borderStrong),
        trackColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.selected) ? c.primary : c.surfaceSunken),
        trackOutlineColor: WidgetStatePropertyAll(c.borderStrong),
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: c.text,
        contentTextStyle: t(CpType.body, c.bg),
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(CpRadius.md)),
      ),
      progressIndicatorTheme: ProgressIndicatorThemeData(color: c.primary, linearTrackColor: c.border, circularTrackColor: c.border),
      iconTheme: IconThemeData(color: c.text, size: CpSize.iconLg),
      extensions: [c, status],
    );
  }
}
