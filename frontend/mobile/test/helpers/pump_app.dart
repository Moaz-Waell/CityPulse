import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

/// Pumps the given child inside the app theme + l10n, like the real app.
extension PumpApp on WidgetTester {
  Future<void> pumpApp(
    Widget child, {
    Brightness brightness = Brightness.light,
    Locale locale = const Locale('en'),
    bool disableAnimations = false,
    List<Override> overrides = const [],
  }) async {
    final arabic = locale.languageCode == 'ar';
    await pumpWidget(
      ProviderScope(
        overrides: overrides,
        child: MaterialApp(
          debugShowCheckedModeBanner: false,
          theme: brightness == Brightness.dark ? CpTheme.dark(arabic: arabic) : CpTheme.light(arabic: arabic),
          locale: locale,
          supportedLocales: AppLocalizations.supportedLocales,
          // material_ui ships its own Material/Cupertino/Widgets delegates (Flutter 3.50 migration guide, step 2).
          localizationsDelegates: const [AppLocalizations.delegate, ...GlobalMaterialLocalizations.delegates],
          home: MediaQuery(
            data: MediaQueryData(disableAnimations: disableAnimations),
            child: Scaffold(body: child),
          ),
        ),
      ),
    );
    await pump();
  }
}
