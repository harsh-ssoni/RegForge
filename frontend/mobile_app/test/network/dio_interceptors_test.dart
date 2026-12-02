import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/core/errors/exceptions.dart';
import 'package:mobile_app/core/network/api_interceptors.dart';
import 'package:mobile_app/services/storage/secure_storage_service.dart';

class MockSecureStorageService extends SecureStorageService {
  String? _session;

  @override
  Future<String?> getSessionId() async => _session;

  @override
  Future<void> saveSessionId(String sessionId) async {
    _session = sessionId;
  }
}

void main() {
  group('Dio Interceptors Tests', () {
    late MockSecureStorageService mockStorage;
    late AuthInterceptor authInterceptor;

    setUp(() {
      mockStorage = MockSecureStorageService();
      authInterceptor = AuthInterceptor(mockStorage);
    });

    test('AuthInterceptor attaches regforge_session cookie when session is stored', () async {
      await mockStorage.saveSessionId('test_session_token_xyz');

      final options = RequestOptions(path: '/api/users/me');
      final handler = RequestInterceptorHandler();

      await authInterceptor.onRequest(options, handler);

      expect(options.headers['Cookie'], 'regforge_session=test_session_token_xyz');
      expect(options.headers['Accept'], 'application/json');
    });

    test('AuthInterceptor extracts Set-Cookie header on response', () async {
      final response = Response(
        requestOptions: RequestOptions(path: '/api/auth/github/callback'),
        headers: Headers.fromMap({
          'set-cookie': ['regforge_session=new_session_abc123; Path=/; HttpOnly'],
        }),
      );

      final handler = ResponseInterceptorHandler();
      await authInterceptor.onResponse(response, handler);

      expect(await mockStorage.getSessionId(), 'new_session_abc123');
    });

    test('ErrorInterceptor maps HTTP status codes to custom AppException', () async {
      final interceptor = ErrorInterceptor();

      // 401 Unauthorized
      final err401 = DioException(
        requestOptions: RequestOptions(path: '/api/users/me'),
        response: Response(
          requestOptions: RequestOptions(path: '/api/users/me'),
          statusCode: 401,
          data: {'detail': 'Invalid session.'},
        ),
      );

      final handler401 = ErrorInterceptorHandler();
      interceptor.onError(err401, handler401);

      try {
        await handler401.future;
        fail('Should have thrown 401');
      } catch (e) {
        final dynamic state = e;
        final dynamic dioErr = state.data ?? state;
        final dynamic appErr = dioErr.error;
        expect(appErr, isA<UnauthorizedException>());
        expect((appErr as UnauthorizedException).statusCode, 401);
      }

      // 404 Not Found
      final err404 = DioException(
        requestOptions: RequestOptions(path: '/api/projects/999'),
        response: Response(
          requestOptions: RequestOptions(path: '/api/projects/999'),
          statusCode: 404,
          data: {'detail': 'Project not found.'},
        ),
      );

      final handler404 = ErrorInterceptorHandler();
      interceptor.onError(err404, handler404);

      try {
        await handler404.future;
        fail('Should have thrown 404');
      } catch (e) {
        final dynamic state = e;
        final dynamic dioErr = state.data ?? state;
        final dynamic appErr = dioErr.error;
        expect(appErr, isA<NotFoundException>());
        expect((appErr as NotFoundException).statusCode, 404);
      }
    });
  });
}
