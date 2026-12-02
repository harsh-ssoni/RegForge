class TextUtils {
  TextUtils._();

  static String shortSha(String? sha) {
    if (sha == null || sha.isEmpty) return '—';
    if (sha.length <= 7) return sha;
    return sha.substring(0, 7);
  }

  static int countWords(String? content) {
    if (content == null || content.trim().isEmpty) return 0;
    return content.trim().split(RegExp(r'\s+')).length;
  }

  static int countLines(String? content) {
    if (content == null || content.isEmpty) return 0;
    return content.split('\n').length;
  }

  static String sanitizeBranch(String? branch, {String defaultBranch = 'main'}) {
    if (branch == null || branch.trim().isEmpty) return defaultBranch;
    return branch.trim();
  }
}

