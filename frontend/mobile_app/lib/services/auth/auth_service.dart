import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:mobile_app/core/network/api_endpoints.dart';
import 'package:mobile_app/core/network/dio_client.dart';
import 'package:mobile_app/models/auth/user_model.dart';
import 'package:mobile_app/services/storage/secure_storage_service.dart';

class AuthService {
  final DioClient _dioClient;
  final SecureStorageService _storageService;

  AuthService({
    required DioClient dioClient,
    required SecureStorageService storageService,
  })  : _dioClient = dioClient,
        _storageService = storageService;

  Future<UserModel> getCurrentUser() async {
    final response = await _dioClient.get(ApiEndpoints.currentUser);
    final data = response.data as Map<String, dynamic>;

    if (data['user'] != null) {
      final user = UserModel.fromJson(data['user'] as Map<String, dynamic>);
      await _storageService.saveCachedUser(jsonEncode(user.toJson()));
      return user;
    }

    throw Exception('User profile response missing user payload');
  }

  Future<UserModel?> getCachedUser() async {
    try {
      final cachedJson = await _storageService.getCachedUser();
      if (cachedJson != null && cachedJson.isNotEmpty) {
        final decoded = jsonDecode(cachedJson) as Map<String, dynamic>;
        return UserModel.fromJson(decoded);
      }
    } catch (e) {
      if (kDebugMode) {
        debugPrint('AuthService: Failed to parse cached user: $e');
      }
    }
    return null;
  }

  Future<void> saveSession(String sessionId) async {
    await _storageService.saveSessionId(sessionId);
  }

  Future<void> saveCachedUser(String userJson) async {
    await _storageService.saveCachedUser(userJson);
  }

  Future<String?> getSession() async {
    return await _storageService.getSessionId();
  }

  Future<bool> hasValidSession() async {
    final session = await _storageService.getSessionId();
    return session != null && session.isNotEmpty;
  }

  Future<void> logout() async {
    try {
      await _dioClient.post(ApiEndpoints.logout);
    } catch (e) {
      if (kDebugMode) {
        debugPrint('AuthService: Backend logout notice (clearing local session regardless): $e');
      }
    } finally {
      await clearLocalSession();
    }
  }

  /// Forget the session on this device without calling the server
  /// (used when the server already rejected it).
  Future<void> clearLocalSession() async {
    await _storageService.deleteSessionId();
    await _storageService.deleteCachedUser();
  }
}

