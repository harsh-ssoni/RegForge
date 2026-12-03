import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/core/theme/app_theme.dart';
import 'package:mobile_app/features/authentication/providers/auth_provider.dart';
import 'package:mobile_app/features/notifications/providers/notifications_provider.dart';
import 'package:mobile_app/router/app_router.dart';
import 'package:mobile_app/services/notifications/deep_link.dart';
import 'package:mobile_app/services/notifications/push_notification_service.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // Must be registered before runApp so FCM can wake the app in the
  // background / from terminated state.
  if (!kIsWeb && (defaultTargetPlatform == TargetPlatform.android || defaultTargetPlatform == TargetPlatform.iOS)) {
    FirebaseMessaging.onBackgroundMessage(firebaseMessagingBackgroundHandler);
  }

  final container = ProviderContainer(
    overrides: [
      authLifecycleHooksProvider.overrideWith(
        (ref) => AuthLifecycleHooks(
          onSignedIn: () async {
            await ref.read(notificationsProvider.notifier).load(silent: true);
            await ref.read(pushNotificationServiceProvider).registerForCurrentUser();
          },
          beforeSignOut: () async {
            await ref.read(pushNotificationServiceProvider).unregisterCurrentDevice();
            ref.read(notificationsProvider.notifier).clear();
          },
        ),
      ),
    ],
  );

  // Captures a notification tap that launched the app before the first
  // frame, so the splash screen can open that document directly.
  await container.read(pushNotificationServiceProvider).start();

  runApp(
    UncontrolledProviderScope(
      container: container,
      child: const RegForgeApp(),
    ),
  );
}

class RegForgeApp extends ConsumerStatefulWidget {
  const RegForgeApp({super.key});

  @override
  ConsumerState<RegForgeApp> createState() => _RegForgeAppState();
}

class _RegForgeAppState extends ConsumerState<RegForgeApp> with WidgetsBindingObserver {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && ref.read(authProvider) is Authenticated) {
      // Pick up anything that finished while the app was backgrounded.
      ref.read(notificationsProvider.notifier).load(silent: true);
    }
  }

  /// Opens a pending notification deep link if the user can see it now.
  /// Splash and login consume it themselves at the end of their flows.
  void _openPendingDeepLink(GoRouter router) {
    if (ref.read(authProvider) is! Authenticated) return;
    final location = router.routerDelegate.currentConfiguration.uri.path;
    if (location == '/splash' || location == '/login' || location.startsWith('/auth')) return;
    final route = ref.read(pendingDeepLinkProvider.notifier).take();
    if (route != null) router.go(route);
  }

  @override
  Widget build(BuildContext context) {
    final router = ref.watch(appRouterProvider);

    // Notification tapped while the app is running (foreground/background).
    ref.listen<String?>(pendingDeepLinkProvider, (_, next) {
      if (next != null) WidgetsBinding.instance.addPostFrameCallback((_) => _openPendingDeepLink(router));
    });

    return MaterialApp.router(
      title: AppConstants.appName,
      debugShowCheckedModeBanner: false,
      theme: AppTheme.lightTheme,
      routerConfig: router,
    );
  }
}
