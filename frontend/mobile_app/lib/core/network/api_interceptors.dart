import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/core/errors/exceptions.dart';
import 'package:mobile_app/services/storage/secure_storage_service.dart';

class AuthInterceptor extends QueuedInterceptor {
  final SecureStorageService _storageService;

  AuthInterceptor(this._storageService);

  @override
  Future<void> onRequest(
    RequestOptions options,
    RequestInterceptorHandler handler,
  ) async {
    options.extra['withCredentials'] = true;
    final sessionId = await _storageService.getSessionId();
    if (sessionId != null && sessionId.isNotEmpty) {
      final existingCookie = options.headers['Cookie'] as String?;
      final sessionCookie = '${AppConstants.sessionCookieName}=$sessionId';

      if (existingCookie != null && existingCookie.isNotEmpty) {
        if (!existingCookie.contains(AppConstants.sessionCookieName)) {
          options.headers['Cookie'] = '$existingCookie; $sessionCookie';
        }
      } else {
        options.headers['Cookie'] = sessionCookie;
      }

      options.headers['Authorization'] = 'Bearer $sessionId';
    }

    options.headers['Accept'] = 'application/json';
    return handler.next(options);
  }

  @override
  Future<void> onResponse(
    Response response,
    ResponseInterceptorHandler handler,
  ) async {
    // Check if server set a new session cookie
    final setCookieHeaders = response.headers['set-cookie'];
    if (setCookieHeaders != null) {
      for (final cookie in setCookieHeaders) {
        if (cookie.contains(AppConstants.sessionCookieName)) {
          final regex = RegExp('${AppConstants.sessionCookieName}=([^;]+)');
          final match = regex.firstMatch(cookie);
          if (match != null && match.groupCount >= 1) {
            final newSessionId = match.group(1);
            if (newSessionId != null && newSessionId.isNotEmpty) {
              await _storageService.saveSessionId(newSessionId);
            }
          }
        }
      }
    }
    return handler.next(response);
  }
}

class SafeLoggingInterceptor extends Interceptor {
  @override
  void onRequest(RequestOptions options, RequestInterceptorHandler handler) {
    if (kDebugMode) {
      debugPrint('--> ${options.method.toUpperCase()} ${options.uri}');
    }
    return handler.next(options);
  }

  @override
  void onResponse(Response response, ResponseInterceptorHandler handler) {
    if (kDebugMode) {
      debugPrint('<-- ${response.statusCode} ${response.requestOptions.uri}');
    }
    return handler.next(response);
  }

  @override
  void onError(DioException err, ErrorInterceptorHandler handler) {
    if (kDebugMode) {
      debugPrint('<-- ERROR [${err.response?.statusCode}] ${err.requestOptions.uri}: ${err.message}');
    }
    return handler.next(err);
  }
}

class ErrorInterceptor extends Interceptor {
  /// Invoked when an authenticated request is rejected with 401, i.e. the
  /// stored session expired or was revoked server-side.
  final void Function()? onUnauthorized;

  ErrorInterceptor({this.onUnauthorized});

  @override
  void onError(DioException err, ErrorInterceptorHandler handler) {
    final response = err.response;
    final statusCode = response?.statusCode;

    String extractMessage() {
      if (response?.data != null) {
        final data = response!.data;
        if (data is Map && data.containsKey('detail')) {
          final detail = data['detail'];
          if (detail is String) return detail;
          if (detail is List && detail.isNotEmpty) {
            final first = detail.first;
            if (first is Map && first.containsKey('msg')) {
              return first['msg'].toString();
            }
          }
        }
        if (data is Map && data.containsKey('message')) {
          return data['message'].toString();
        }
      }
      return err.message ?? 'An unexpected error occurred.';
    }

    final message = extractMessage();

    AppException appException;
    switch (statusCode) {
      case 401:
        appException = UnauthorizedException(message: message, statusCode: 401);
        final path = err.requestOptions.path;
        if (!path.contains('/api/auth/')) onUnauthorized?.call();
        break;
      case 404:
        appException = NotFoundException(message: message, statusCode: 404);
        break;
      case 409:
        appException = ConflictException(message: message, statusCode: 409);
        break;
      case 422:
        appException = ValidationException(
          message: message,
          statusCode: 422,
          details: response?.data,
        );
        break;
      case 500:
      case 502:
      case 503:
        appException = ServerException(message: message, statusCode: statusCode);
        break;
      default:
        if (err.type == DioExceptionType.connectionTimeout ||
            err.type == DioExceptionType.receiveTimeout ||
            err.type == DioExceptionType.sendTimeout ||
            err.type == DioExceptionType.connectionError) {
          appException = const NetworkException();
        } else {
          appException = AppException(message: message, statusCode: statusCode);
        }
    }

    return handler.reject(
      DioException(
        requestOptions: err.requestOptions,
        response: err.response,
        type: err.type,
        error: appException,
        message: appException.message,
      ),
    );
  }
}

