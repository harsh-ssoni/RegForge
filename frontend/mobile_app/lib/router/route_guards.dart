import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/features/authentication/providers/auth_provider.dart';

class RouteGuards {
  RouteGuards._();

  /// Redirects for signed-out users and for signed-in users on /login.
  ///
  /// Deep links from notifications are not handled here: they are kept in
  /// [pendingDeepLinkProvider] and opened once the user is signed in, so a
  /// tap that requires re-login still lands on the right document.
  static String? authGuard(
    BuildContext context,
    GoRouterState state,
    AuthState authState,
  ) {
    final location = state.matchedLocation;
    final isSplash = location == '/splash';
    final isAuthFlow = location == '/login' || location.startsWith('/auth');

    if (isSplash) return null;
    // Session not checked yet (e.g. app restored straight onto a route).
    if (authState is AuthInitial) return isAuthFlow ? null : '/splash';
    // Mid-transition (signing in/out): stay put until it resolves.
    if (authState is AuthLoading) return null;

    final isAuthenticated = authState is Authenticated;
    if (!isAuthenticated && !isAuthFlow) return '/login';
    if (isAuthenticated && location == '/login') return '/dashboard';
    return null;
  }
}
