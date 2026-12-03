import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/features/authentication/providers/auth_provider.dart';
import 'package:mobile_app/services/notifications/deep_link.dart';
import 'package:mobile_app/shared/widgets/app_button.dart';
import 'package:mobile_app/shared/widgets/regforge_logo.dart';

class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  bool _isLaunching = false;

  Future<void> _onSignInWithGitHub() async {
    setState(() => _isLaunching = true);

    final result = await context.push<bool>('/auth/github-oauth');

    if (!mounted) return;
    setState(() => _isLaunching = false);

    if (result == true || ref.read(authProvider) is Authenticated) {
      final pending = ref.read(pendingDeepLinkProvider.notifier).take();
      context.go(pending ?? '/dashboard');
    }
  }

  @override
  Widget build(BuildContext context) {
    final authState = ref.watch(authProvider);

    return Scaffold(
      backgroundColor: AppColors.background,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 28.0),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              const Spacer(),
              const RegForgeLogo(size: 104),
              const SizedBox(height: 28),
              const Text(
                'Welcome to ${AppConstants.appName}',
                style: AppTypography.h1,
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 10),
              const Text(
                'AI-Powered DevOps & Repository Intelligence Platform for Modern Engineering Teams.',
                style: AppTypography.bodySmall,
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 36),

              if (authState is Unauthenticated && authState.reason != null) ...[
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                  decoration: BoxDecoration(
                    color: AppColors.warningBg,
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Row(
                    children: [
                      const Icon(Icons.lock_clock_rounded, color: AppColors.warning, size: 20),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          authState.reason!,
                          style: AppTypography.caption.copyWith(color: AppColors.textPrimary),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 20),
              ],
              if (ref.watch(pendingDeepLinkProvider) != null) ...[
                Text(
                  'Sign in to open the documentation from your notification.',
                  style: AppTypography.caption.copyWith(color: AppColors.primaryPurple),
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 16),
              ],
              if (authState is AuthError) ...[
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                  decoration: BoxDecoration(
                    color: AppColors.errorBg,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppColors.errorBorder),
                  ),
                  child: Row(
                    children: [
                      const Icon(Icons.error_outline_rounded, color: AppColors.error, size: 20),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          authState.message,
                          style: AppTypography.caption.copyWith(color: AppColors.error),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 20),
              ],

              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: AppColors.border),
                  boxShadow: const [
                    BoxShadow(
                      color: AppColors.shadow,
                      blurRadius: 16,
                      offset: Offset(0, 4),
                    ),
                  ],
                ),
                child: Column(
                  children: [
                    AppButton(
                      label: 'Sign in with GitHub',
                      onPressed: _onSignInWithGitHub,
                      isLoading: _isLaunching || authState is AuthLoading,
                      variant: AppButtonVariant.primary,
                      width: double.infinity,
                      height: 48,
                      icon: const Icon(
                        Icons.code_rounded,
                        color: Colors.white,
                        size: 20,
                      ),
                    ),
                    const SizedBox(height: 16),
                    Text(
                      'Requires an active GitHub account with repository permissions.',
                      style: AppTypography.caption.copyWith(fontSize: 11),
                      textAlign: TextAlign.center,
                    ),
                    if (kIsWeb) ...[
                      const SizedBox(height: 12),
                      TextButton.icon(
                        onPressed: _onSignInWithGitHub,
                        icon: const Icon(Icons.hub_rounded, size: 16),
                        label: const Text('Connect to FastAPI Backend API'),
                        style: TextButton.styleFrom(
                          foregroundColor: AppColors.primaryPurple,
                          textStyle: AppTypography.caption.copyWith(fontWeight: FontWeight.w600),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              const Spacer(),
              Text(
                'RegForge Mobile v${AppConstants.appVersion}',
                style: AppTypography.caption,
              ),
              const SizedBox(height: 16),
            ],
          ),
        ),
      ),
    );
  }
}
