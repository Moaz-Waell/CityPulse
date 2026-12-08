import 'dart:typed_data';

import 'package:citypulse_mobile/core/media/audio_recorder.dart';
import 'package:citypulse_mobile/core/media/presigned_uploader.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_ports.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'voice_note_uploader.g.dart';

/// [VoiceUploader] on [PresignedUploader] (no `Authorization`, exactly the
/// issued headers — CLAUDE.md §12).
class PresignedVoiceUploader implements VoiceUploader {
  new(this._uploader);

  final PresignedUploader _uploader;

  @override
  Future<void> put(AudioUploadTicket ticket, Uint8List bytes) async {
    try {
      await _uploader.upload(PresignedTarget(url: ticket.url, method: ticket.method, headers: ticket.headers), bytes);
    } on PresignedUrlExpired {
      throw const VoiceUploadFailed(expired: true);
    } on PresignedUploadFailed {
      throw const VoiceUploadFailed();
    }
  }
}

/// [VoiceRecorder] on [AudioClipRecorder] (`record` 7).
class RecordVoiceRecorder implements VoiceRecorder {
  new(this._recorder);

  final AudioClipRecorder _recorder;

  @override
  Future<bool> ensurePermission() => _recorder.ensurePermission();

  @override
  Future<void> start() => _recorder.start();

  @override
  Future<Uint8List?> stop() => _recorder.stop();

  @override
  Future<void> cancel() => _recorder.cancel();
}

@Riverpod(keepAlive: true)
VoiceUploader voiceUploader(Ref ref) => PresignedVoiceUploader(ref.watch(presignedUploaderProvider));

@Riverpod(keepAlive: true)
VoiceRecorder voiceRecorder(Ref ref) {
  final recorder = AudioClipRecorder();
  ref.onDispose(recorder.dispose);
  return RecordVoiceRecorder(recorder);
}
