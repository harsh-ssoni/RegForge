import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:mobile_app/config/app_constants.dart';

class SecureStorageService {
  final FlutterSecureStorage _storage;

  SecureStorageService({FlutterSecureStorage? storage})
      : _storage = storage ??
            const FlutterSecureStorage(
              aOptions: AndroidOptions(encryptedSharedPreferences: true),
              iOptions: IOSOptions(accessibility: KeychainAccessibility.first_unlock),
            );

  Future<void> saveSessionId(String sessionId) async {
    await _storage.write(key: AppConstants.secureStorageSessionKey, value: sessionId);
  }

  Future<String?> getSessionId() async {
    return await _storage.read(key: AppConstants.secureStorageSessionKey);
  }

  Future<void> deleteSessionId() async {
    await _storage.delete(key: AppConstants.secureStorageSessionKey);
  }

  Future<void> saveCachedUser(String userJson) async {
    await _storage.write(key: AppConstants.secureStorageUserKey, value: userJson);
  }

  Future<String?> getCachedUser() async {
    return await _storage.read(key: AppConstants.secureStorageUserKey);
  }

  Future<void> deleteCachedUser() async {
    await _storage.delete(key: AppConstants.secureStorageUserKey);
  }

  Future<void> clearAll() async {
    await _storage.deleteAll();
  }
}

