class GitHubRepositoryModel {
  final int id;
  final int githubRepoId;
  final String name;
  final String fullName;
  final String ownerLogin;
  final bool isPrivate;
  final String? htmlUrl;
  final String? defaultBranch;
  final DateTime? lastGithubActivityAt;

  const GitHubRepositoryModel({
    required this.id,
    required this.githubRepoId,
    required this.name,
    required this.fullName,
    required this.ownerLogin,
    this.isPrivate = false,
    this.htmlUrl,
    this.defaultBranch,
    this.lastGithubActivityAt,
  });

  factory GitHubRepositoryModel.fromJson(Map<String, dynamic> json) {
    DateTime? parsedDate;
    if (json['last_github_activity_at'] != null) {
      parsedDate = DateTime.tryParse(json['last_github_activity_at'].toString());
    }

    return GitHubRepositoryModel(
      id: json['id'] as int? ?? 0,
      githubRepoId: json['github_repo_id'] as int? ?? 0,
      name: json['name'] as String? ?? '',
      fullName: json['full_name'] as String? ?? '',
      ownerLogin: json['owner_login'] as String? ?? '',
      isPrivate: json['is_private'] as bool? ?? false,
      htmlUrl: json['html_url'] as String?,
      defaultBranch: json['default_branch'] as String? ?? 'main',
      lastGithubActivityAt: parsedDate,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'github_repo_id': githubRepoId,
      'name': name,
      'full_name': fullName,
      'owner_login': ownerLogin,
      'is_private': isPrivate,
      'html_url': htmlUrl,
      'default_branch': defaultBranch,
      'last_github_activity_at': lastGithubActivityAt?.toIso8601String(),
    };
  }
}

