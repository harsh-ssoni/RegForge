/// Mirrors the backend `DocumentationStatusResponse`
/// (`GET /api/projects/{id}/documentation/status`).
class DocumentationStatusModel {
  final bool hasDocumentation;
  final int? documentationId;
  final int? latestVersionId;
  final int? versionNumber;

  /// Latest version status (queued | generating | ready | failed), or
  /// "stale" / "none" as computed by the backend.
  final String status;
  final bool isStale;

  /// Commit the latest documentation was generated from.
  final String? sourceCommitSha;

  /// Current head commit of the repository, if known.
  final String? currentCommitSha;

  const DocumentationStatusModel({
    required this.hasDocumentation,
    this.documentationId,
    this.latestVersionId,
    this.versionNumber,
    required this.status,
    this.isStale = false,
    this.sourceCommitSha,
    this.currentCommitSha,
  });

  bool get isGenerating => status == 'queued' || status == 'generating';
  bool get isFailed => status == 'failed';

  factory DocumentationStatusModel.fromJson(Map<String, dynamic> json) {
    return DocumentationStatusModel(
      hasDocumentation: json['has_documentation'] as bool? ?? false,
      documentationId: json['documentation_id'] as int?,
      latestVersionId: json['latest_version_id'] as int?,
      versionNumber: json['version_number'] as int?,
      status: json['status'] as String? ?? 'none',
      isStale: json['is_stale'] as bool? ?? false,
      sourceCommitSha: json['source_commit_sha'] as String?,
      currentCommitSha: json['current_commit_sha'] as String?,
    );
  }

  Map<String, dynamic> toJson() => {
        'has_documentation': hasDocumentation,
        'documentation_id': documentationId,
        'latest_version_id': latestVersionId,
        'version_number': versionNumber,
        'status': status,
        'is_stale': isStale,
        'source_commit_sha': sourceCommitSha,
        'current_commit_sha': currentCommitSha,
      };
}
