import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/features/authentication/providers/auth_provider.dart';
import 'package:mobile_app/models/auth/user_model.dart';
import 'package:mobile_app/providers/app_providers.dart';
import 'package:mobile_app/services/notifications/push_notification_service.dart';
import 'package:mobile_app/shared/widgets/app_button.dart';
import 'package:url_launcher/url_launcher.dart';

class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  Future<void> _confirmSignOut(BuildContext context, WidgetRef ref) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        title: const Text('Sign out of RegForge?', style: AppTypography.h4),
        content: const Text(
          'Your active session will be removed from this device.',
          style: AppTypography.bodySmall,
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(
              backgroundColor: AppColors.error,
              foregroundColor: Colors.white,
            ),
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Sign Out'),
          ),
        ],
      ),
    );

    if (confirmed == true) {
      await ref.read(authProvider.notifier).logout();
      if (context.mounted) {
        context.go('/login');
      }
    }
  }

  Future<void> _openGitHubProfile(String? url) async {
    if (url != null && url.isNotEmpty) {
      final uri = Uri.parse(url);
      if (await canLaunchUrl(uri)) {
        await launchUrl(uri, mode: LaunchMode.externalApplication);
      }
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final authState = ref.watch(authProvider);
    final config = ref.watch(appConfigProvider);

    UserModel? user;
    if (authState is Authenticated) {
      user = authState.user;
    }

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Profile & Identity'),
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(20.0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // User Identity Card
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: AppColors.border),
                  boxShadow: const [
                    BoxShadow(
                      color: AppColors.shadow,
                      blurRadius: 12,
                      offset: Offset(0, 4),
                    ),
                  ],
                ),
                child: Row(
                  children: [
                    CircleAvatar(
                      radius: 32,
                      backgroundColor: AppColors.lightPurpleBg,
                      backgroundImage: (user?.avatarUrl != null && user!.avatarUrl!.isNotEmpty)
                          ? NetworkImage(user.avatarUrl!)
                          : null,
                      child: (user?.avatarUrl == null || user!.avatarUrl!.isEmpty)
                          ? const Icon(Icons.person, color: AppColors.primaryPurple, size: 32)
                          : null,
                    ),
                    const SizedBox(width: 16),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            user?.displayName ?? 'RegForge Engineer',
                            style: AppTypography.h3,
                          ),
                          const SizedBox(height: 2),
                          Text(
                            '@${user?.githubUsername ?? "github"}',
                            style: AppTypography.bodySmall.copyWith(color: AppColors.primaryPurple),
                          ),
                          if (user?.profileUrl != null) ...[
                            const SizedBox(height: 8),
                            InkWell(
                              onTap: () => _openGitHubProfile(user?.profileUrl),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  const Icon(Icons.open_in_new_rounded, size: 14, color: AppColors.textSecondary),
                                  const SizedBox(width: 4),
                                  Text(
                                    'View on GitHub',
                                    style: AppTypography.caption.copyWith(color: AppColors.textSecondary),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                  ],
                ),
              ),

              const SizedBox(height: 24),
              const Text('Environment & Session', style: AppTypography.h4),
              const SizedBox(height: 12),

              Container(
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppColors.border),
                ),
                child: Column(
                  children: [
                    _buildSettingsTile(
                      icon: Icons.cloud_outlined,
                      title: 'Backend API',
                      subtitle: config.apiBaseUrl,
                    ),
                    const Divider(height: 1),
                    _buildSettingsTile(
                      icon: Icons.language_rounded,
                      title: 'Web Application',
                      subtitle: config.webAppUrl,
                    ),
                    const Divider(height: 1),
                    _buildSettingsTile(
                      icon: Icons.security_rounded,
                      title: 'Session Storage',
                      subtitle: 'Encrypted Hardware Keystore',
                    ),
                    const Divider(height: 1),
                    _buildSettingsTile(
                      icon: Icons.layers_outlined,
                      title: 'Environment',
                      subtitle: config.environment.toUpperCase(),
                    ),
                    const Divider(height: 1),
                    _buildSettingsTile(
                      icon: Icons.notifications_active_outlined,
                      title: 'Push Notifications',
                      subtitle: _pushStatusLabel(ref.watch(pushStatusProvider)),
                    ),
                    const Divider(height: 1),
                    _buildSettingsTile(
                      icon: Icons.monitor_heart_outlined,
                      title: 'System Health',
                      subtitle: 'API, worker, databases and Ollama status',
                      onTap: () => context.push('/profile/system-health'),
                    ),
                  ],
                ),
              ),

              const SizedBox(height: 36),

              AppButton(
                label: 'Sign Out',
                onPressed: () => _confirmSignOut(context, ref),
                variant: AppButtonVariant.danger,
                width: double.infinity,
                icon: const Icon(Icons.logout_rounded, size: 18, color: AppColors.error),
              ),

              const SizedBox(height: 24),
              Center(
                child: Text(
                  '${AppConstants.appName} Mobile • Version ${AppConstants.appVersion}',
                  style: AppTypography.caption,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  String _pushStatusLabel(PushStatus status) {
    switch (status) {
      case PushStatus.enabled:
        return 'On: alerts arrive even when the phone is locked';
      case PushStatus.serverPushDisabled:
        return 'Device registered; server has no Firebase credentials yet';
      case PushStatus.permissionDenied:
        return 'Blocked: allow notifications in Android settings';
      case PushStatus.notConfigured:
        return 'Unavailable: this build has no Firebase configuration';
      case PushStatus.unsupported:
        return 'Not supported on this platform';
      case PushStatus.idle:
        return 'Registering...';
    }
  }

  Widget _buildSettingsTile({
    required IconData icon,
    required String title,
    required String subtitle,
    VoidCallback? onTap,
  }) {
    final tile = Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      child: Row(
        children: [
          Icon(icon, size: 20, color: AppColors.textSecondary),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: AppTypography.labelMedium),
                const SizedBox(height: 2),
                Text(subtitle, style: AppTypography.bodySmall.copyWith(fontSize: 12)),
              ],
            ),
          ),
        ],
      ),
    );
    if (onTap == null) return tile;
    return InkWell(
      onTap: onTap,
      child: Row(
        children: [
          Expanded(child: tile),
          const Padding(
            padding: EdgeInsets.only(right: 12),
            child: Icon(Icons.chevron_right_rounded, color: AppColors.textMuted),
          ),
        ],
      ),
    );
  }
}
