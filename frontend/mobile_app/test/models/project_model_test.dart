import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/models/documentation/documentation_status_model.dart';
import 'package:mobile_app/models/project/analysis_model.dart';
import 'package:mobile_app/models/project/project_model.dart';

void main() {
  group('Project and Analysis Models Tests', () {
    test('ProjectModel parses from JSON correctly', () {
      final json = {
        'id': 12,
        'name': 'Medify Backend',
        'description': 'Healthcare platform APIs',
        'repository_id': 26,
        'repository_name': 'Harsh-s7-hub/medify_backend',
        'repository_url': 'https://github.com/Harsh-s7-hub/medify_backend',
        'repository_access_active': true,
        'current_analysis_id': 5,
        'created_at': '2026-10-28T14:30:00Z',
      };

      final project = ProjectModel.fromJson(json);

      expect(project.id, 12);
      expect(project.name, 'Medify Backend');
      expect(project.repositoryName, 'Harsh-s7-hub/medify_backend');
      expect(project.repositoryAccessActive, isTrue);
      expect(project.currentAnalysisId, 5);
      expect(project.createdAt, isNotNull);
    });

    test('ProjectAnalysisModel parses and validates status helpers', () {
      final json = {
        'id': 5,
        'project_id': 12,
        'commit_sha': 'abc1234def5678',
        'analysis_number': 1,
        'status': 'completed',
        'files_scanned': 25,
        'files_parsed': 24,
        'files_failed': 1,
        'parse_errors': 0,
      };

      final analysis = ProjectAnalysisModel.fromJson(json);

      expect(analysis.id, 5);
      expect(analysis.isCompleted, isTrue);
      expect(analysis.isRunning, isFalse);
      expect(analysis.filesScanned, 25);
      expect(analysis.filesParsed, 24);
      expect(analysis.filesFailed, 1);
    });

    test('DocumentationStatusModel parses the backend status payload', () {
      // Shape returned by DocumentationStaleService.get_status().
      final json = {
        'has_documentation': true,
        'documentation_id': 4,
        'latest_version_id': 17,
        'version_number': 2,
        'status': 'stale',
        'is_stale': true,
        'source_commit_sha': 'a1b2c3d4e5',
        'current_commit_sha': 'c8f9a1b2c3',
      };

      final status = DocumentationStatusModel.fromJson(json);

      expect(status.hasDocumentation, isTrue);
      expect(status.isStale, isTrue);
      expect(status.latestVersionId, 17);
      expect(status.versionNumber, 2);
      expect(status.sourceCommitSha, 'a1b2c3d4e5');
      expect(status.currentCommitSha, 'c8f9a1b2c3');
    });

    test('DocumentationStatusModel handles a project without documentation', () {
      final status = DocumentationStatusModel.fromJson({
        'has_documentation': false,
        'documentation_id': null,
        'latest_version_id': null,
        'version_number': null,
        'status': 'none',
        'is_stale': false,
        'source_commit_sha': null,
        'current_commit_sha': null,
      });
      expect(status.hasDocumentation, isFalse);
      expect(status.latestVersionId, isNull);
      expect(status.isGenerating, isFalse);
    });
  });
}

