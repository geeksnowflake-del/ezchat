// 用户资料、多设备会话及分层权限客户端状态模型。

class UserProfile {
  final int id;
  final String username;
  final String nickname;
  final String role;
  final bool isActive;
  final DateTime createdAt;

  const UserProfile({
    required this.id,
    required this.username,
    required this.nickname,
    required this.role,
    required this.isActive,
    required this.createdAt,
  });

  factory UserProfile.fromJson(Map<String, dynamic> json) {
    return UserProfile(
      id: json['id'] as int,
      username: json['username'] as String,
      nickname: json['nickname'] as String,
      role: json['role'] as String? ?? 'user',
      isActive: json['is_active'] as bool? ?? true,
      createdAt: DateTime.parse(json['created_at'] as String),
    );
  }
}

class DeviceItem {
  final int id;
  final String deviceId;
  final String deviceName;
  final String platform;
  final DateTime lastActiveAt;
  final bool isCurrent;

  const DeviceItem({
    required this.id,
    required this.deviceId,
    required this.deviceName,
    required this.platform,
    required this.lastActiveAt,
    required this.isCurrent,
  });

  factory DeviceItem.fromJson(Map<String, dynamic> json) {
    return DeviceItem(
      id: json['id'] as int,
      deviceId: json['device_id'] as String,
      deviceName: json['device_name'] as String? ?? '未知设备',
      platform: json['platform'] as String? ?? 'unknown',
      lastActiveAt: DateTime.parse(json['last_active_at'] as String),
      isCurrent: json['is_current'] as bool? ?? false,
    );
  }
}

/// 客户端接收的安全权限状态：
/// - showAiAutoReplyUi 为 false 时，前端彻底隐藏 AI 的存在；
/// - 通知判断开关不向客户端暴露，仅通过 backgroundGuardNeeded 静默控制安卓后台守护。
class AiClientStatus {
  final int userId;
  final bool showAiAutoReplyUi;
  final bool autoReplyEnabled;
  final String autoReplyPersona;
  final bool fullscreenEnabled;
  final bool backgroundGuardNeeded;

  const AiClientStatus({
    required this.userId,
    required this.showAiAutoReplyUi,
    required this.autoReplyEnabled,
    required this.autoReplyPersona,
    required this.fullscreenEnabled,
    required this.backgroundGuardNeeded,
  });

  factory AiClientStatus.empty() => const AiClientStatus(
        userId: 0,
        showAiAutoReplyUi: false,
        autoReplyEnabled: false,
        autoReplyPersona: '',
        fullscreenEnabled: true,
        backgroundGuardNeeded: false,
      );

  factory AiClientStatus.fromJson(Map<String, dynamic> json) {
    return AiClientStatus(
      userId: json['user_id'] as int? ?? 0,
      showAiAutoReplyUi: json['show_ai_auto_reply_ui'] as bool? ?? false,
      autoReplyEnabled: json['auto_reply_enabled'] as bool? ?? false,
      autoReplyPersona: json['auto_reply_persona'] as String? ?? '',
      fullscreenEnabled: json['fullscreen_enabled'] as bool? ?? true,
      backgroundGuardNeeded: json['background_guard_needed'] as bool? ?? false,
    );
  }
}
