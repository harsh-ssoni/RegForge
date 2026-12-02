import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/core/theme/app_theme.dart';
import 'package:mobile_app/features/authentication/presentation/screens/login_screen.dart';
import 'package:mobile_app/features/splash/presentation/screens/splash_screen.dart';
import 'package:mobile_app/providers/app_providers.dart';
import 'package:mobile_app/services/storage/secure_storage_service.dart';

class MockTestSecureStorageService extends SecureStorageService {
  @override
  Future<String?> getSessionId() async => null;

  @override
  Future<String?> getCachedUser() async => null;

  @override
  Future<void> saveSessionId(String sessionId) async {}

  @override
  Future<void> deleteSessionId() async {}

  @override
  Future<void> saveCachedUser(String userJson) async {}

  @override
  Future<void> deleteCachedUser() async {}

  @override
  Future<void> clearAll() async {}
}

void main() {
  group('RegForge UI Smoke Tests', () {
    testWidgets('SplashScreen renders RegForge branding and loading indicator',
        (WidgetTester tester) async {
      final router = GoRouter(
        initialLocation: '/splash',
        routes: [
          GoRoute(path: '/splash', builder: (_, __) => const SplashScreen()),
          GoRoute(path: '/login', builder: (_, __) => const SizedBox()),
          GoRoute(path: '/dashboard', builder: (_, __) => const SizedBox()),
        ],
      );

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            secureStorageProvider.overrideWithValue(MockTestSecureStorageService()),
          ],
          child: MaterialApp.router(
            theme: AppTheme.lightTheme,
            routerConfig: router,
          ),
        ),
      );

      // Verify branding and spinner on splash screen
      expect(find.text(AppConstants.appName), findsOneWidget);
      expect(find.text(AppConstants.appTagline), findsOneWidget);
      expect(find.byType(CircularProgressIndicator), findsOneWidget);

      // Drain pending timers and navigation from splash screen
      await tester.pump(const Duration(milliseconds: 800));
      await tester.pumpAndSettle();
    });

    testWidgets('LoginScreen renders welcome message and GitHub sign-in button',
        (WidgetTester tester) async {
      final router = GoRouter(
        initialLocation: '/login',
        routes: [
          GoRoute(path: '/login', builder: (_, __) => const LoginScreen()),
        ],
      );

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            secureStorageProvider.overrideWithValue(MockTestSecureStorageService()),
          ],
          child: MaterialApp.router(
            theme: AppTheme.lightTheme,
            routerConfig: router,
          ),
        ),
      );

      await tester.pumpAndSettle();

      expect(find.text('Welcome to ${AppConstants.appName}'), findsOneWidget);
      expect(find.text('Sign in with GitHub'), findsOneWidget);
      expect(find.byIcon(Icons.code_rounded), findsOneWidget);
    });
  });
}
