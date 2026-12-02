import 'package:mobile_app/core/network/api_endpoints.dart';
import 'package:mobile_app/core/network/dio_client.dart';
import 'package:mobile_app/models/repository/repository_model.dart';

class GitHubApiService {
  final DioClient _dioClient;

  GitHubApiService(this._dioClient);

  Future<List<GitHubRepositoryModel>> getRepositories() async {
    final response = await _dioClient.get(ApiEndpoints.githubRepositories);
    final data = response.data as Map<String, dynamic>;
    final repos = data['repositories'] as List<dynamic>? ?? [];
    return repos
        .map((r) => GitHubRepositoryModel.fromJson(r as Map<String, dynamic>))
        .toList();
  }

  Future<Map<String, dynamic>> getAppInfo() async {
    final response = await _dioClient.get(ApiEndpoints.githubAppInfo);
    return response.data as Map<String, dynamic>;
  }
}

