import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/config/env/app_env.dart';
import 'package:mobile_app/core/theme/app_theme.dart';
import 'package:mobile_app/router/app_router.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // Initialize environment variables (.env)
  await AppEnv.init();

  runApp(
    const ProviderScope(
      child: RegForgeApp(),
    ),
  );
}

class RegForgeApp extends ConsumerWidget {
  const RegForgeApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(appRouterProvider);

    return MaterialApp.router(
      title: AppConstants.appName,
      debugShowCheckedModeBanner: false,
      theme: AppTheme.lightTheme,
      routerConfig: router,
    );
  }
}
