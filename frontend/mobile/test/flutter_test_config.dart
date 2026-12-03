import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

/// Loads the bundled IBM Plex fonts and Phosphor icon fonts so widget and
/// golden tests render real glyphs instead of the "Ahem" test font.
Future<void> testExecutable(FutureOr<void> Function() testMain) async {
  TestWidgetsFlutterBinding.ensureInitialized();
  await _loadFonts();
  await testMain();
}

const _families = <String, List<String>>{
  'IBM Plex Sans': ['assets/fonts/IBMPlexSans-Regular.ttf', 'assets/fonts/IBMPlexSans-Medium.ttf', 'assets/fonts/IBMPlexSans-SemiBold.ttf'],
  'IBM Plex Sans Arabic': [
    'assets/fonts/IBMPlexSansArabic-Regular.ttf',
    'assets/fonts/IBMPlexSansArabic-Medium.ttf',
    'assets/fonts/IBMPlexSansArabic-SemiBold.ttf',
  ],
  'IBM Plex Mono': ['assets/fonts/IBMPlexMono-Regular.ttf', 'assets/fonts/IBMPlexMono-Medium.ttf', 'assets/fonts/IBMPlexMono-SemiBold.ttf'],
  'packages/phosphoricons_flutter/PhosphorRegular': ['packages/phosphoricons_flutter/lib/fonts/Phosphor.ttf'],
  'packages/phosphoricons_flutter/PhosphorFill': ['packages/phosphoricons_flutter/lib/fonts/Phosphor-Fill.ttf'],
};

Future<void> _loadFonts() async {
  for (final MapEntry(key: family, value: assets) in _families.entries) {
    final loader = FontLoader(family);
    for (final asset in assets) {
      loader.addFont(rootBundle.load(asset));
    }
    await loader.load();
  }
}
