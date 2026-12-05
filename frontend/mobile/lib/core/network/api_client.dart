import 'package:citypulse_mobile/app/env/env.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/network/auth_interceptor.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/core/network/trace_interceptor.dart';
import 'package:dio/dio.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'api_client.g.dart';

/// Connect and receive timeouts (P1-05 R1).
const apiTimeout = Duration(seconds: 10);

/// Base options shared by both Dio instances: `API_BASE_URL` from
/// `--dart-define-from-file`, JSON in/out, 10 s timeouts.
BaseOptions apiBaseOptions({String? baseUrl}) => BaseOptions(
  baseUrl: baseUrl ?? Env.apiBaseUrl,
  connectTimeout: apiTimeout,
  receiveTimeout: apiTimeout,
  contentType: Headers.jsonContentType,
  headers: {'Accept': 'application/json, application/problem+json'},
);

/// Dio **without** the auth interceptor: used only by the session endpoints
/// (`/auth/login`, `/auth/refresh`, `/auth/logout`, `/me` during restore), so a
/// refresh can never trigger another refresh.
@Riverpod(keepAlive: true)
Dio authDio(Ref ref) {
  final dio = Dio(apiBaseOptions())..interceptors.add(TraceInterceptor());
  ref.onDispose(dio.close);
  return dio;
}

/// The app's single API client: trace + auth (refresh once on 401) interceptors.
@Riverpod(keepAlive: true)
ApiClient apiClient(Ref ref) {
  final dio = Dio(apiBaseOptions());
  dio.interceptors.addAll([TraceInterceptor(), AuthInterceptor(tokens: ref.read(sessionControllerProvider.notifier), dio: dio)]);
  ref.onDispose(dio.close);
  return ApiClient(dio);
}

/// Thin wrapper over [Dio]: returns the decoded JSON body (`null` for 204) and
/// throws a [Problem] for every failure, so feature code handles one error type.
///
/// Paths are absolute from the gateway root, e.g. `/api/civic/categories`.
class ApiClient {
  new(this.dio);

  /// For streaming/multipart cases the helpers do not cover. Errors from it are
  /// [DioException]s: convert with `ProblemMapper.fromDioException`.
  final Dio dio;

  Future<Object?> get(String path, {Map<String, dynamic>? query, Map<String, String>? headers}) => _send(
    () => dio.get<Object?>(
      path,
      queryParameters: query,
      options: Options(headers: headers),
    ),
  );

  Future<Object?> post(String path, {Object? body, Map<String, String>? headers}) => _send(
    () => dio.post<Object?>(
      path,
      data: body,
      options: Options(headers: headers),
    ),
  );

  Future<Object?> put(String path, {Object? body, Map<String, String>? headers}) => _send(
    () => dio.put<Object?>(
      path,
      data: body,
      options: Options(headers: headers),
    ),
  );

  Future<Object?> patch(String path, {Object? body, Map<String, String>? headers}) => _send(
    () => dio.patch<Object?>(
      path,
      data: body,
      options: Options(headers: headers),
    ),
  );

  Future<Object?> delete(String path, {Object? body, Map<String, String>? headers}) => _send(
    () => dio.delete<Object?>(
      path,
      data: body,
      options: Options(headers: headers),
    ),
  );

  static Future<Object?> _send(Future<Response<Object?>> Function() call) async {
    try {
      final data = (await call()).data;
      return data == '' ? null : data;
    } on DioException catch (e) {
      throw ProblemMapper.fromDioException(e);
    }
  }
}
