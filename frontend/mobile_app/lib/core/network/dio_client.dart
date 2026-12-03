import 'package:dio/dio.dart';
import 'package:mobile_app/config/app_config.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/core/network/api_interceptors.dart';
import 'package:mobile_app/services/storage/secure_storage_service.dart';

class DioClient {
  final Dio dio;
  final AppConfig config;
  final SecureStorageService storageService;

  DioClient({
    required this.config,
    required this.storageService,
    Dio? customDio,
    void Function()? onUnauthorized,
  }) : dio = customDio ?? Dio() {
    dio.options = BaseOptions(
      baseUrl: config.apiBaseUrl,
      connectTimeout: config.connectTimeout,
      receiveTimeout: config.receiveTimeout,
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        // Lets the backend attribute traffic/latency to the mobile client.
        'X-RegForge-Client': 'mobile/${AppConstants.appVersion}',
      },
      validateStatus: (status) => status != null && status >= 200 && status < 300,
      extra: {
        'withCredentials': true,
      },
    );

    dio.interceptors.addAll([
      AuthInterceptor(storageService),
      SafeLoggingInterceptor(),
      ErrorInterceptor(onUnauthorized: onUnauthorized),
    ]);
  }

  Future<Response<T>> get<T>(
    String path, {
    Map<String, dynamic>? queryParameters,
    Options? options,
    CancelToken? cancelToken,
  }) async {
    return await dio.get<T>(
      path,
      queryParameters: queryParameters,
      options: options,
      cancelToken: cancelToken,
    );
  }

  Future<Response<T>> post<T>(
    String path, {
    dynamic data,
    Map<String, dynamic>? queryParameters,
    Options? options,
    CancelToken? cancelToken,
  }) async {
    return await dio.post<T>(
      path,
      data: data,
      queryParameters: queryParameters,
      options: options,
      cancelToken: cancelToken,
    );
  }

  Future<Response<T>> put<T>(
    String path, {
    dynamic data,
    Map<String, dynamic>? queryParameters,
    Options? options,
    CancelToken? cancelToken,
  }) async {
    return await dio.put<T>(
      path,
      data: data,
      queryParameters: queryParameters,
      options: options,
      cancelToken: cancelToken,
    );
  }

  Future<Response<T>> delete<T>(
    String path, {
    dynamic data,
    Map<String, dynamic>? queryParameters,
    Options? options,
    CancelToken? cancelToken,
  }) async {
    return await dio.delete<T>(
      path,
      data: data,
      queryParameters: queryParameters,
      options: options,
      cancelToken: cancelToken,
    );
  }
}

