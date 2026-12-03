import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/features/authentication/providers/auth_provider.dart';
import 'package:mobile_app/services/notifications/deep_link.dart';
import 'package:mobile_app/shared/widgets/regforge_logo.dart';

class SplashScreen extends ConsumerStatefulWidget {
  const SplashScreen({super.key});

  @override
  ConsumerState<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends ConsumerState<SplashScreen> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _initSession();
    });
  }

  Future<void> _initSession() async {
    // Artificial minimum delay for smooth visual transition
    await Future.wait([
      ref.read(authProvider.notifier).checkAuthStatus(),
      Future.delayed(const Duration(milliseconds: 700)),
    ]);

    if (!mounted) return;

    final authState = ref.read(authProvider);
    if (authState is Authenticated) {
      // A notification tap that launched the app opens its document directly.
      final pending = ref.read(pendingDeepLinkProvider.notifier).take();
      context.go(pending ?? '/dashboard');
    } else {
      // Keep any pending deep link: it opens right after sign-in.
      context.go('/login');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      body: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const RegForgeLogo(size: 104),
            const SizedBox(height: 24),
            const Text(
              AppConstants.appName,
              style: AppTypography.h1,
            ),
            const SizedBox(height: 8),
            const Text(
              AppConstants.appTagline,
              style: AppTypography.bodySmall,
            ),
            const SizedBox(height: 48),
            const SizedBox(
              width: 24,
              height: 24,
              child: CircularProgressIndicator(
                strokeWidth: 2.5,
                valueColor: AlwaysStoppedAnimation<Color>(AppColors.primaryPurple),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
