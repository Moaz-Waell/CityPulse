import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

/// AC7: colours come only from the generated `tokens.g.dart`
/// (DESIGN_SYSTEM §9 "no `Color(0x` outside tokens.g.dart"), and fonts are bundled.
void main() {
  test('no raw Color literals in lib/ outside generated files', () {
    final rawColor = RegExp(r'Color\(\s*0x|Color\.fromARGB\(|Color\.fromRGBO\(');
    final offenders = <String>[];
    final files = Directory('lib')
        .listSync(recursive: true)
        .whereType<File>()
        .where((f) => f.path.endsWith('.dart') && !f.path.endsWith('.g.dart') && !f.path.endsWith('.freezed.dart'));
    for (final file in files) {
      final lines = file.readAsLinesSync();
      for (var i = 0; i < lines.length; i++) {
        if (rawColor.hasMatch(lines[i])) offenders.add('${file.path}:${i + 1}: ${lines[i].trim()}');
      }
    }
    expect(files, isNotEmpty);
    expect(offenders, isEmpty, reason: 'Use tokens.g.dart / CpSemanticColors instead:\n${offenders.join('\n')}');
  });

  test('the generated token file is the one place that defines colours', () {
    final tokens = File('lib/core/design_system/tokens.g.dart').readAsStringSync();
    expect(tokens, contains('GENERATED FILE'));
    expect(RegExp(r'Color\(0x').allMatches(tokens).length, greaterThan(50));
  });

  test('IBM Plex Sans / Sans Arabic / Mono are bundled and registered', () {
    final pubspec = File('pubspec.yaml').readAsStringSync();
    for (final family in ['IBM Plex Sans', 'IBM Plex Sans Arabic', 'IBM Plex Mono']) {
      expect(pubspec, contains('family: $family'));
    }
    final assets = RegExp(r'asset: (assets/fonts/\S+\.ttf)').allMatches(pubspec).map((m) => m.group(1)!).toList();
    expect(assets, hasLength(9));
    for (final path in assets) {
      expect(File(path).existsSync(), isTrue, reason: '$path missing');
    }
    expect(File('assets/fonts/OFL.txt').existsSync(), isTrue, reason: 'font licence must ship with the fonts');
  });
}
