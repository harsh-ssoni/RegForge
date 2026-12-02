import 'package:mobile_app/config/env/app_env.dart';
import 'package:mobile_app/config/app_constants.dart';

class AppConfig {
  final String apiBaseUrl;
  final String webAppUrl;
  final String environment;
  final bool isProduction;
  final Duration connectTimeout;
  final Duration receiveTimeout;

  const AppConfig({
    required this.apiBaseUrl,
    required this.webAppUrl,
    required this.environment,
    required this.isProduction,
    this.connectTimeout = AppConstants.connectTimeout,
    this.receiveTimeout = AppConstants.receiveTimeout,
  });

  factory AppConfig.fromEnv() {
    return AppConfig(
      apiBaseUrl: AppEnv.apiBaseUrl,
      webAppUrl: AppEnv.webAppUrl,
      environment: AppEnv.environment,
      isProduction: AppEnv.isProduction,
    );
  }
}

