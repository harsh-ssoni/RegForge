import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/features/authentication/providers/auth_provider.dart';
import 'package:mobile_app/models/auth/user_model.dart';
import 'package:mobile_app/services/auth/auth_service.dart';

class MockAuthService implements AuthService {
  String? _session;
  UserModel? mockUser;

  @override
  Future<String?> getSession() async => _session;

  @override
  Future<bool> hasValidSession() async => _session != null && _session!.isNotEmpty;

  @override
  Future<void> saveSession(String sessionId) async {
    _session = sessionId;
  }

  @override
  Future<void> saveCachedUser(String userJson) async {}

  @override
  Future<UserModel> getCurrentUser() async {
    if (_session == null) throw Exception('Not authenticated');
    return mockUser ??
        const UserModel(
          id: 1,
          githubId: 12345,
          githubUsername: 'testuser',
          name: 'Test Engineer',
        );
  }

  @override
  Future<UserModel?> getCachedUser() async => mockUser;

  @override
  Future<void> logout() async {
    _session = null;
    mockUser = null;
  }
}

void main() {
  group('AuthNotifier State Machine Tests', () {
    late MockAuthService mockAuthService;
    late AuthNotifier authNotifier;

    setUp(() {
      mockAuthService = MockAuthService();
      authNotifier = AuthNotifier(mockAuthService);
    });

    test('Initial state is AuthInitial', () {
      expect(authNotifier.state, isA<AuthInitial>());
    });

    test('Transitions to Unauthenticated if no session exists on startup', () async {
      await authNotifier.checkAuthStatus();
      expect(authNotifier.state, isA<Unauthenticated>());
    });

    test('Transitions to Authenticated when session is acquired', () async {
      final success = await authNotifier.handleSessionAcquired('valid_token_123');

      expect(success, isTrue);
      expect(authNotifier.state, isA<Authenticated>());
      final authenticated = authNotifier.state as Authenticated;
      expect(authenticated.user.githubUsername, 'testuser');
    });

    test('Transitions to Unauthenticated on logout', () async {
      await authNotifier.handleSessionAcquired('valid_token_123');
      expect(authNotifier.state, isA<Authenticated>());

      await authNotifier.logout();
      expect(authNotifier.state, isA<Unauthenticated>());
    });
  });
}
