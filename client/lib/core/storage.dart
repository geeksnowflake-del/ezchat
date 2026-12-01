import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:uuid/uuid.dart';

/// 本地持久化存储封装：保存服务器地址、登录凭证、设备唯一 ID 与云端同步游标。
class AppStorage {
  static const _kServerUrl = 'ezchat_server_url';
  static const _kToken = 'ezchat_access_token';
  static const _kDeviceId = 'ezchat_device_id';
  static const _kLastMsgId = 'ezchat_last_synced_msg_id';

  final SharedPreferences _prefs;

  AppStorage(this._prefs);

  static Future<AppStorage> create() async {
    final prefs = await SharedPreferences.getInstance();
    return AppStorage(prefs);
  }

  /// 网页版（如 Safari PWA）默认自动识别当前打开的服务器域名与端口，省去亲友手动输入。
  String get serverUrl {
    final saved = _prefs.getString(_kServerUrl);
    if (saved != null && saved.isNotEmpty) return saved;
    if (kIsWeb && Uri.base.hasAuthority) {
      return Uri.base.origin;
    }
    return 'http://127.0.0.1:8000';
  }
  Future<void> setServerUrl(String url) => _prefs.setString(_kServerUrl, url);

  String? get token => _prefs.getString(_kToken);
  Future<void> setToken(String? token) async {
    if (token == null || token.isEmpty) {
      await _prefs.remove(_kToken);
    } else {
      await _prefs.setString(_kToken, token);
    }
  }

  /// 为每台安装实例生成并永久记住一个稳定 UUID，用于后端多设备同时在线管理。
  Future<String> getOrCreateDeviceId() async {
    final existing = _prefs.getString(_kDeviceId);
    if (existing != null && existing.isNotEmpty) {
      return existing;
    }
    final generated = const Uuid().v4();
    await _prefs.setString(_kDeviceId, generated);
    return generated;
  }

  int get lastSyncedMessageId => _prefs.getInt(_kLastMsgId) ?? 0;
  Future<void> setLastSyncedMessageId(int id) async {
    if (id > lastSyncedMessageId) {
      await _prefs.setInt(_kLastMsgId, id);
    }
  }

  Future<void> clearSession() async {
    await _prefs.remove(_kToken);
    await _prefs.remove(_kLastMsgId);
  }
}
