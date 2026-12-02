class DocumentationStatusModel {
  final int projectId;
  final bool isStale;
  final String? latestCommitSha;
  final String? docCommitSha;
  final int divergenceCommitsCount;
  final int? activeVersionNumber;
  final String status;

  const DocumentationStatusModel({
    required this.projectId,
    required this.isStale,
    this.latestCommitSha,
    this.docCommitSha,
    this.divergenceCommitsCount = 0,
    this.activeVersionNumber,
    required this.status,
  });

  factory DocumentationStatusModel.fromJson(Map<String, dynamic> json) {
    return DocumentationStatusModel(
      projectId: json['project_id'] as int? ?? 0,
      isStale: json['is_stale'] as bool? ?? false,
      latestCommitSha: json['latest_commit_sha'] as String?,
      docCommitSha: json['doc_commit_sha'] as String?,
      divergenceCommitsCount: json['divergence_commits_count'] as int? ?? 0,
      activeVersionNumber: json['active_version_number'] as int?,
      status: json['status'] as String? ?? 'active',
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'project_id': projectId,
      'is_stale': isStale,
      'latest_commit_sha': latestCommitSha,
      'doc_commit_sha': docCommitSha,
      'divergence_commits_count': divergenceCommitsCount,
      'active_version_number': activeVersionNumber,
      'status': status,
    };
  }
}

