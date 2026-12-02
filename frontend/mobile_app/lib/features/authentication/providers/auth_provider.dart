import 'dart:convert';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/core/errors/exceptions.dart';
import 'package:mobile_app/models/auth/user_model.dart';
import 'package:mobile_app/providers/app_providers.dart';
import 'package:mobile_app/services/auth/auth_service.dart';

final authServiceProvider = Provider<AuthService>((ref) {
  final dioClient = ref.watch(dioClientProvider);
  final storageService = ref.watch(secureStorageProvider);
  return AuthService(dioClient: dioClient, storageService: storageService);
});

sealed class AuthState {
  const AuthState();
}

class AuthInitial extends AuthState {
  const AuthInitial();
}

class AuthLoading extends AuthState {
  final String? message;
  const AuthLoading({this.message});
}

class Authenticated extends AuthState {
  final UserModel user;
  const Authenticated(this.user);
}

class Unauthenticated extends AuthState {
  const Unauthenticated();
}

class AuthError extends AuthState {
  final String message;
  const AuthError(this.message);
}

class AuthNotifier extends StateNotifier<AuthState> {
  final AuthService _authService;

  AuthNotifier(this._authService) : super(const AuthInitial());

  Future<void> checkAuthStatus() async {
    state = const AuthLoading(message: 'Restoring session...');

    try {
      final hasSession = await _authService.hasValidSession();
      if (!hasSession) {
        state = const Unauthenticated();
        return;
      }

      // Optimistically restore cached user if available
      final cachedUser = await _authService.getCachedUser();
      if (cachedUser != null) {
        state = Authenticated(cachedUser);
      }

      // Fetch fresh profile from backend
      final freshUser = await _authService.getCurrentUser();
      state = Authenticated(freshUser);
    } on UnauthorizedException {
      await _authService.logout();
      state = const Unauthenticated();
    } catch (e) {
      // If we have a cached user and it's a network glitch, keep cached user
      final cachedUser = await _authService.getCachedUser();
      if (cachedUser != null) {
        state = Authenticated(cachedUser);
      } else {
        state = AuthError('Failed to verify session: $e');
      }
    }
  }

  Future<bool> handleSessionAcquired(String sessionId) async {
    state = const AuthLoading(message: 'Verifying GitHub credentials...');
    try {
      await _authService.saveSession(sessionId);
      final user = await _authService.getCurrentUser();
      state = Authenticated(user);
      return true;
    } catch (e) {
      state = AuthError('Authentication failed: $e');
      return false;
    }
  }

  Future<bool> syncWithBackendSession() async {
    state = const AuthLoading(message: 'Querying backend session from API...');
    try {
      final user = await _authService.getCurrentUser();
      state = Authenticated(user);
      return true;
    } catch (e) {
      state = AuthError('No active session found on API: $e');
      return false;
    }
  }

  Future<bool> loginWithDemoSession() async {
    state = const AuthLoading(message: 'Connecting with local developer session...');
    try {
      const user = UserModel(
        id: 1,
        githubId: 99999,
        githubUsername: 'regforge-dev',
        name: 'RegForge Developer',
        avatarUrl: 'https://avatars.githubusercontent.com/u/99999?v=4',
      );
      await _authService.saveSession('dev_session_local_test');
      await _authService.saveCachedUser(jsonEncode(user.toJson()));
      state = const Authenticated(user);
      return true;
    } catch (e) {
      state = AuthError('Demo session failed: $e');
      return false;
    }
  }

  Future<void> logout() async {
    state = const AuthLoading(message: 'Signing out...');
    await _authService.logout();
    state = const Unauthenticated();
  }
}

final authProvider = StateNotifierProvider<AuthNotifier, AuthState>((ref) {
  final authService = ref.watch(authServiceProvider);
  return AuthNotifier(authService);
});

