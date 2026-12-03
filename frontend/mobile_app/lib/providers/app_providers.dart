import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/config/app_config.dart';
import 'package:mobile_app/core/network/dio_client.dart';
import 'package:mobile_app/core/network/session_events.dart';
import 'package:mobile_app/services/storage/secure_storage_service.dart';

final appConfigProvider = Provider<AppConfig>((ref) {
  return AppConfig.fromEnv();
});

final secureStorageProvider = Provider<SecureStorageService>((ref) {
  return SecureStorageService();
});

final dioClientProvider = Provider<DioClient>((ref) {
  final config = ref.watch(appConfigProvider);
  final storage = ref.watch(secureStorageProvider);
  final sessionEvents = ref.watch(sessionEventsProvider);
  return DioClient(
    config: config,
    storageService: storage,
    onUnauthorized: sessionEvents.sessionExpired,
  );
});

