import 'dart:convert';
import 'dart:io';

import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../../helpers/pump_app.dart';

Map<String, dynamic> _arb(String locale) => jsonDecode(File('lib/core/l10n/app_$locale.arb').readAsStringSync()) as Map<String, dynamic>;

void main() {
  test('app_en.arb and app_ar.arb have the same keys', () {
    Set<String> keys(String l) => _arb(l).keys.where((k) => !k.startsWith('@')).toSet();
    expect(keys('ar'), keys('en'));
  });

  test('supported locales are English and Arabic', () {
    expect(AppLocalizations.supportedLocales.map((l) => l.languageCode), containsAll(['en', 'ar']));
  });

  testWidgets('Arabic locale renders right-to-left', (tester) async {
    late TextDirection direction;
    await tester.pumpApp(
      Builder(
        builder: (context) {
          direction = Directionality.of(context);
          return Text(AppLocalizations.of(context).sosBarLabel);
        },
      ),
      locale: const Locale('ar'),
    );
    expect(direction, TextDirection.rtl);
    expect(find.text('استغاثة طارئة'), findsOneWidget);
  });

  testWidgets('English locale renders left-to-right', (tester) async {
    late TextDirection direction;
    await tester.pumpApp(
      Builder(
        builder: (context) {
          direction = Directionality.of(context);
          return const SizedBox();
        },
      ),
    );
    expect(direction, TextDirection.ltr);
  });
}
