import 'dart:io';
import 'dart:typed_data';

import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:record/record.dart';

/// The SOS voice note recorder (C-07): AAC-LC in an `.m4a` file
/// (`audio/mp4`), mono 44.1 kHz at 64 kbit/s (≈ 80 KB for 10 s), written to
/// the app's cache directory and deleted after it is read.
class AudioClipRecorder {
  new({AudioRecorder? recorder, Directory? directory})
    : _recorder = recorder ?? AudioRecorder(),
      _dir = directory ?? Directory('${Directory.systemTemp.path}${Platform.pathSeparator}sos_audio');

  static const config = RecordConfig(bitRate: 64000, numChannels: 1);

  final AudioRecorder _recorder;
  final Directory _dir;
  String? _path;

  /// Asks for `RECORD_AUDIO` when needed (`record` shows the system dialog).
  Future<bool> ensurePermission() => _recorder.hasPermission();

  Future<void> start() async {
    if (!_dir.existsSync()) await _dir.create(recursive: true);
    final path = '${_dir.path}${Platform.pathSeparator}voice_note_${DateTime.now().microsecondsSinceEpoch}.m4a';
    _path = path;
    await _recorder.start(config, path: path);
  }

  /// Stops and returns the clip bytes (the file is deleted), or `null`.
  Future<Uint8List?> stop() async {
    final path = await _recorder.stop() ?? _path;
    _path = null;
    if (path == null) return null;
    final file = File(path);
    if (!file.existsSync()) return null;
    try {
      return await file.readAsBytes();
    } finally {
      await _delete(file);
    }
  }

  Future<void> cancel() async {
    final path = _path;
    _path = null;
    try {
      await _recorder.cancel();
    } on Object {
      AppLog.warn('voice note: cancel failed');
    }
    if (path != null) await _delete(File(path));
  }

  Future<void> dispose() => _recorder.dispose();

  static Future<void> _delete(File f) async {
    try {
      if (f.existsSync()) await f.delete();
    } on FileSystemException {
      AppLog.warn('voice note: temp file could not be deleted');
    }
  }
}
