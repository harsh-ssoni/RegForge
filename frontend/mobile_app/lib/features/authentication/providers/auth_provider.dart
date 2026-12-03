import 'dart:async';

import 'package:flutter/foundation.dart' show kIsWeb;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/core/errors/exceptions.dart';
import 'package:mobile_app/core/network/session_events.dart';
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
  /// Optional reason shown on the login screen (e.g. session expired).
  final String? reason;
  const Unauthenticated({this.reason});
}

class AuthError extends AuthState {
  final String message;
  const AuthError(this.message);
}

/// Hooks run around sign-in / sign-out (push registration lives here so the
/// auth layer doesn't depend on Firebase).
class AuthLifecycleHooks {
  final Future<void> Function()? onSignedIn;
  final Future<void> Function()? beforeSignOut;
  const AuthLifecycleHooks({this.onSignedIn, this.beforeSignOut});
}

final authLifecycleHooksProvider = Provider<AuthLifecycleHooks>((ref) => const AuthLifecycleHooks());

class AuthNotifier extends StateNotifier<AuthState> {
  final AuthService _authService;
  final AuthLifecycleHooks _hooks;
  StreamSubscription<void>? _expirySub;

  /// In a browser the session lives in the backend's HttpOnly cookie, which
  /// the app cannot read; it is sent automatically with API requests.
  final bool _cookieSession;

  AuthNotifier(
    this._authService, {
    SessionEvents? sessionEvents,
    AuthLifecycleHooks? hooks,
    bool? cookieSession,
  })  : _hooks = hooks ?? const AuthLifecycleHooks(),
        _cookieSession = cookieSession ?? kIsWeb,
        super(const AuthInitial()) {
    _expirySub = sessionEvents?.onExpired.listen((_) => handleSessionExpired());
  }

  @override
  void dispose() {
    _expirySub?.cancel();
    super.dispose();
  }

  Future<void> checkAuthStatus() async {
    state = const AuthLoading(message: 'Restoring session...');

    try {
      final hasSession = await _authService.hasValidSession();
      if (!hasSession) {
        if (_cookieSession) {
          // Browser: returning from GitHub sign-in sets only the cookie.
          try {
            final user = await _authService.getCurrentUser();
            state = Authenticated(user);
            _runSignedInHook();
            return;
          } catch (_) {
            // No cookie session either: fall through to the login screen.
          }
        }
        state = const Unauthenticated();
        return;
      }

      // Optimistically restore cached user if available
      final cachedUser = await _authService.getCachedUser();
      if (cachedUser != null) {
        state = Authenticated(cachedUser);
      }

      // Validate against the backend (also catches expired sessions).
      final freshUser = await _authService.getCurrentUser();
      state = Authenticated(freshUser);
      _runSignedInHook();
    } on UnauthorizedException {
      await _authService.clearLocalSession();
      state = const Unauthenticated(reason: 'Your session expired. Please sign in again.');
    } catch (e) {
      // Offline or server down: keep a cached user so docs already loaded
      // stay browsable; API calls will surface their own errors.
      final cachedUser = await _authService.getCachedUser();
      if (cachedUser != null) {
        state = Authenticated(cachedUser);
      } else {
        state = AuthError('Could not reach RegForge to verify your session: $e');
      }
    }
  }

  Future<bool> handleSessionAcquired(String sessionId) async {
    state = const AuthLoading(message: 'Verifying GitHub credentials...');
    try {
      await _authService.saveSession(sessionId);
      final user = await _authService.getCurrentUser();
      state = Authenticated(user);
      _runSignedInHook();
      return true;
    } catch (e) {
      await _authService.clearLocalSession();
      state = AuthError('Authentication failed: $e');
      return false;
    }
  }

  /// Web-only fallback: reuse a session cookie the browser already holds.
  Future<bool> syncWithBackendSession() async {
    state = const AuthLoading(message: 'Checking for an active session...');
    try {
      final user = await _authService.getCurrentUser();
      state = Authenticated(user);
      _runSignedInHook();
      return true;
    } catch (e) {
      state = AuthError('No active session found: $e');
      return false;
    }
  }

  /// Called when any API request is rejected with 401.
  Future<void> handleSessionExpired() async {
    if (state is! Authenticated) return;
    await _authService.clearLocalSession();
    state = const Unauthenticated(reason: 'Your session expired. Please sign in again.');
  }

  Future<void> logout() async {
    state = const AuthLoading(message: 'Signing out...');
    try {
      await _hooks.beforeSignOut?.call();
    } catch (_) {}
    await _authService.logout();
    state = const Unauthenticated();
  }

  void _runSignedInHook() {
    // Fire-and-forget: push registration must never block sign-in.
    _hooks.onSignedIn?.call().catchError((_) {});
  }
}

final authProvider = StateNotifierProvider<AuthNotifier, AuthState>((ref) {
  return AuthNotifier(
    ref.watch(authServiceProvider),
    sessionEvents: ref.watch(sessionEventsProvider),
    hooks: ref.watch(authLifecycleHooksProvider),
  );
});
