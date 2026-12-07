import 'dart:io';
import 'dart:typed_data';

import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'kyc_temp_store.g.dart';

/// The only place raw ID/selfie photos touch the disk (P2-05 R3): one folder
/// in the app's temp/cache directory. A camera file is moved here right after
/// capture and deleted after compression; [clear] removes everything (after a
/// successful submit, on cancel, and when the intro opens in case a previous
/// run was cut off). Paths are never logged.
class KycTempStore {
  new(this.root);

  final Directory root;

  /// Moves the camera's file into the KYC folder; returns the new path.
  Future<String> adopt(String cameraPath) async {
    await root.create(recursive: true);
    final source = File(cameraPath);
    final target = '${root.path}${Platform.pathSeparator}${DateTime.now().microsecondsSinceEpoch}.jpg';
    try {
      return (await source.rename(target)).path;
    } on FileSystemException {
      final copy = await source.copy(target);
      await _deleteQuietly(source);
      return copy.path;
    }
  }

  Future<Uint8List> read(String path) => File(path).readAsBytes();

  Future<void> delete(String path) => _deleteQuietly(File(path));

  Future<void> clear() async {
    try {
      if (root.existsSync()) await root.delete(recursive: true);
    } on FileSystemException {
      AppLog.warn('kyc: temp folder could not be cleared');
    }
  }

  static Future<void> _deleteQuietly(File f) async {
    try {
      if (f.existsSync()) await f.delete();
    } on FileSystemException {
      AppLog.warn('kyc: temp file could not be deleted');
    }
  }
}

/// `Directory.systemTemp` is the app's cache directory in a Flutter app.
@Riverpod(keepAlive: true)
KycTempStore kycTempStore(Ref ref) => KycTempStore(Directory('${Directory.systemTemp.path}${Platform.pathSeparator}kyc_capture'));
