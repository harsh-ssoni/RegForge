import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/models/documentation/documentation_models.dart';

void main() {
  group('Documentation Models Tests', () {
    test('DocumentationVersionModel parses JSON and computes status helpers correctly', () {
      final json = {
        'id': 101,
        'documentation_id': 14,
        'analysis_id': 8,
        'version_number': 3,
        'source_commit_sha': '8f7e6d5c4b3a',
        'content': '# Medify Backend Architecture\n\nHigh performance API services.',
        'ai_generated_content': '# Medify Backend Architecture',
        'status': 'ready',
        'model_name': 'qwen2.5-coder:7b',
        'failure_reason': null,
        'created_at': '2026-10-28T16:00:00Z',
        'updated_at': '2026-10-28T16:05:00Z',
      };

      final version = DocumentationVersionModel.fromJson(json);

      expect(version.id, 101);
      expect(version.documentationId, 14);
      expect(version.versionNumber, 3);
      expect(version.isReady, isTrue);
      expect(version.isInProgress, isFalse);
      expect(version.content, contains('Medify Backend Architecture'));
      expect(version.modelName, 'qwen2.5-coder:7b');
    });

    test('DocumentationCatalogItem parses grouped project documentation', () {
      final json = {
        'id': 14,
        'project_id': 20,
        'project_name': 'Medify Project',
        'repository_name': 'Harsh-s7-hub/medify_backend',
        'title': 'Repository Documentation',
        'status': 'active',
        'versions': [
          {
            'id': 101,
            'version_number': 2,
            'source_commit_sha': '8f7e6d5c4b3a',
            'status': 'ready',
            'created_at': '2026-10-28T16:00:00Z',
            'word_count': 1200,
            'line_count': 140,
          },
          {
            'id': 100,
            'version_number': 1,
            'source_commit_sha': '1a2b3c4d5e6f',
            'status': 'ready',
            'created_at': '2026-10-27T10:00:00Z',
            'word_count': 950,
            'line_count': 110,
          }
        ]
      };

      final item = DocumentationCatalogItem.fromJson(json);

      expect(item.id, 14);
      expect(item.projectName, 'Medify Project');
      expect(item.versions.length, 2);
      expect(item.latestVersion?.versionNumber, 2);
      expect(item.isStale, isFalse);
    });

    test('DocumentationCommitResponse parses commit payload', () {
      final json = {
        'commit_sha': '3c2b1a0f9e8d',
        'html_url': 'https://github.com/Harsh-s7-hub/medify_backend/commit/3c2b1a0f9e8d',
        'file_path': 'README.md',
        'branch': 'main',
      };

      final response = DocumentationCommitResponse.fromJson(json);

      expect(response.commitSha, '3c2b1a0f9e8d');
      expect(response.filePath, 'README.md');
      expect(response.branch, 'main');
    });
  });
}

