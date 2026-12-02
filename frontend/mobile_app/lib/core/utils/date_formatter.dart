import 'package:intl/intl.dart';

class DateFormatter {
  DateFormatter._();

  static String formatRelative(DateTime? dateTime) {
    if (dateTime == null) return 'Recently';

    final now = DateTime.now().toUtc();
    final localTime = dateTime.toUtc();
    final difference = now.difference(localTime);

    if (difference.inSeconds < 60) {
      return 'Just now';
    } else if (difference.inMinutes < 60) {
      return '${difference.inMinutes}m ago';
    } else if (difference.inHours < 24) {
      return '${difference.inHours}h ago';
    } else if (difference.inDays == 1) {
      return 'Yesterday';
    } else if (difference.inDays < 30) {
      return '${difference.inDays}d ago';
    } else {
      return DateFormat('MMM d, yyyy').format(dateTime.toLocal());
    }
  }

  static String formatFull(DateTime? dateTime) {
    if (dateTime == null) return 'N/A';
    return DateFormat('yyyy-MM-dd HH:mm:ss').format(dateTime.toLocal());
  }

  static String formatShort(DateTime? dateTime) {
    if (dateTime == null) return 'N/A';
    return DateFormat('MMM d, HH:mm').format(dateTime.toLocal());
  }
}

