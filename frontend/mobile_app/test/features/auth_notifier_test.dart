import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/core/network/session_events.dart';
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
  Future<void> clearLocalSession() async {
    _session = null;
  }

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
      authNotifier = AuthNotifier(mockAuthService, cookieSession: false);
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

    test('Server-side session expiry (401) signs the user out with a reason', () async {
      final events = SessionEvents();
      final notifier = AuthNotifier(mockAuthService, sessionEvents: events);
      await notifier.handleSessionAcquired('valid_token_123');
      expect(notifier.state, isA<Authenticated>());

      events.sessionExpired();
      await Future<void>.delayed(Duration.zero);
      await Future<void>.delayed(Duration.zero);

      expect(notifier.state, isA<Unauthenticated>());
      expect((notifier.state as Unauthenticated).reason, contains('expired'));
      expect(await mockAuthService.hasValidSession(), isFalse);
      notifier.dispose();
      events.dispose();
    });

    test('Sign-in and sign-out run the push registration hooks', () async {
      var signedIn = 0;
      var signedOut = 0;
      final notifier = AuthNotifier(
        mockAuthService,
        hooks: AuthLifecycleHooks(
          onSignedIn: () async => signedIn++,
          beforeSignOut: () async => signedOut++,
        ),
      );
      await notifier.handleSessionAcquired('valid_token_123');
      await Future<void>.delayed(Duration.zero);
      expect(signedIn, 1);
      await notifier.logout();
      expect(signedOut, 1);
    });

    test('Browser: restores a cookie-only session after returning from GitHub', () async {
      final cookieService = _CookieOnlyAuthService();
      final notifier = AuthNotifier(cookieService, cookieSession: true);
      await notifier.checkAuthStatus();
      expect(notifier.state, isA<Authenticated>());
    });

    test('Browser: no cookie session shows the login screen', () async {
      final notifier = AuthNotifier(mockAuthService, cookieSession: true);
      await notifier.checkAuthStatus();
      expect(notifier.state, isA<Unauthenticated>());
    });
  });
}

/// No stored session id, but the backend accepts the browser's cookie.
class _CookieOnlyAuthService extends MockAuthService {
  @override
  Future<bool> hasValidSession() async => false;

  @override
  Future<UserModel> getCurrentUser() async => const UserModel(
        id: 1,
        githubId: 12345,
        githubUsername: 'cookieuser',
        name: 'Cookie User',
      );
}
