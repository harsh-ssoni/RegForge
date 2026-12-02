import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/features/authentication/providers/auth_provider.dart';

class RouteGuards {
  RouteGuards._();

  static String? authGuard(
    BuildContext context,
    GoRouterState state,
    AuthState authState,
  ) {
    final isAuthenticated = authState is Authenticated;
    final isLoggingIn = state.matchedLocation == '/login' ||
        state.matchedLocation.startsWith('/auth');
    final isSplash = state.matchedLocation == '/splash';

    if (isSplash) return null;

    if (!isAuthenticated && !isLoggingIn) {
      return '/login';
    }

    if (isAuthenticated && isLoggingIn) {
      return '/dashboard';
    }

    return null;
  }
}
