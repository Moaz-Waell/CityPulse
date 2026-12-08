import 'dart:io';

import 'package:citypulse_mobile/core/media/audio_recorder.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:record/record.dart';

class _MockRecorder extends Mock implements AudioRecorder;

void main() {
  late Directory dir;
  late _MockRecorder rec;
  late AudioClipRecorder clip;

  setUpAll(() => registerFallbackValue(const RecordConfig()));

  setUp(() {
    dir = Directory.systemTemp.createTempSync('sos_audio_test');
    rec = _MockRecorder();
    clip = AudioClipRecorder(recorder: rec, directory: dir);
  });

  tearDown(() {
    if (dir.existsSync()) dir.deleteSync(recursive: true);
  });

  test('AAC-LC mono .m4a; stop returns the bytes and deletes the file', () async {
    String? path;
    when(() => rec.start(any(), path: any(named: 'path'))).thenAnswer((inv) async {
      path = inv.namedArguments[#path] as String;
      File(path!).writeAsBytesSync([1, 2, 3]);
    });
    when(rec.stop).thenAnswer((_) async => path);
    await clip.start();
    final config = verify(() => rec.start(captureAny(), path: any(named: 'path'))).captured.single as RecordConfig;
    expect(config.encoder, AudioEncoder.aacLc);
    expect(config.numChannels, 1);
    expect(path, endsWith('.m4a'));
    expect(await clip.stop(), [1, 2, 3]);
    expect(File(path!).existsSync(), isFalse);
  });

  test('cancel removes the partial file', () async {
    String? path;
    when(() => rec.start(any(), path: any(named: 'path'))).thenAnswer((inv) async {
      path = inv.namedArguments[#path] as String;
      File(path!).writeAsBytesSync([9]);
    });
    when(rec.cancel).thenAnswer((_) async {});
    await clip.start();
    await clip.cancel();
    expect(File(path!).existsSync(), isFalse);
  });
}
