import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

/// 远端最新发行版元数据（对应 GitHub Releases latest 中的 version.json）。
class RemoteReleaseInfo {
  final int buildNumber;
  final String versionName;
  final String apkUrl;
  final String notes;

  const RemoteReleaseInfo({
    required this.buildNumber,
    required this.versionName,
    required this.apkUrl,
    required this.notes,
  });

  factory RemoteReleaseInfo.fromJson(Map<String, dynamic> json) {
    return RemoteReleaseInfo(
      buildNumber: (json['build_number'] as num?)?.toInt() ?? 0,
      versionName: json['version_name'] as String? ?? 'latest',
      apkUrl: json['apk_url'] as String? ?? AppUpdater.defaultApkUrl,
      notes: json['notes'] as String? ?? '最新正式签名版，支持直接覆盖升级',
    );
  }
}

/// 本机已安装版本信息。
class LocalAppVersion {
  final String versionName;
  final int buildNumber;

  const LocalAppVersion({
    required this.versionName,
    required this.buildNumber,
  });
}

/// 安卓内置自更新下载器（基于 Dio 流式下载 + 原生 FileProvider 拉起覆盖安装）。
class AppUpdater {
  static const _channel = MethodChannel('com.ezchat.ezchat_client/overlay');
  static const defaultVersionJsonUrl =
      'https://github.com/geeksnowflake-del/ezchat/releases/download/latest/version.json';
  static const defaultApkUrl =
      'https://github.com/geeksnowflake-del/ezchat/releases/download/latest/ezchat-android.apk';

  static bool get isSupported =>
      !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  static String applyMirrorPrefix(String url, String mirrorPrefix) {
    final prefix = mirrorPrefix.trim();
    if (prefix.isEmpty) return url;
    final cleanPrefix = prefix.endsWith('/') ? prefix : '$prefix/';
    return '$cleanPrefix$url';
  }

  /// 读取本机安卓安装包的版本名与 buildNumber。
  static Future<LocalAppVersion> getLocalVersion() async {
    if (!isSupported) {
      return const LocalAppVersion(versionName: 'web', buildNumber: 0);
    }
    try {
      final map = await _channel.invokeMapMethod<String, dynamic>('getAppVersion');
      return LocalAppVersion(
        versionName: map?['versionName'] as String? ?? '1.0.0',
        buildNumber: (map?['buildNumber'] as num?)?.toInt() ?? 1,
      );
    } catch (_) {
      return const LocalAppVersion(versionName: '1.0.0', buildNumber: 1);
    }
  }

  /// 解析 version.json 响应（兼容 Map 或 GitHub octet-stream 返回的原始 JSON 字符串）。
  static RemoteReleaseInfo parseReleaseData(dynamic raw) {
    final decoded = raw is String ? jsonDecode(raw) : raw;
    if (decoded is Map<String, dynamic>) {
      return RemoteReleaseInfo.fromJson(decoded);
    }
    throw Exception('版本描述文件格式异常，请稍后重试');
  }

  /// 拉取 GitHub Release 最新版本信息（不走受限流的 GitHub API）。
  static Future<RemoteReleaseInfo> checkLatestRelease({
    String mirrorPrefix = '',
  }) async {
    final dio = Dio(
      BaseOptions(
        connectTimeout: const Duration(seconds: 12),
        receiveTimeout: const Duration(seconds: 15),
        // GitHub Release 资产返回 application/octet-stream，必须用 plain 读取后手动 jsonDecode
        responseType: ResponseType.plain,
      ),
    );
    final url = applyMirrorPrefix(defaultVersionJsonUrl, mirrorPrefix);
    final resp = await dio.get<String>(url);
    return parseReleaseData(resp.data);
  }

  /// 流式下载最新 APK 到应用专属缓存目录，回调实时进度。
  static Future<String> downloadApk({
    required String apkUrl,
    required String mirrorPrefix,
    required void Function(int received, int total) onProgress,
    CancelToken? cancelToken,
  }) async {
    final cacheDir =
        await _channel.invokeMethod<String>('getUpdateCacheDir') ?? '';
    if (cacheDir.isEmpty) {
      throw Exception('无法获取应用缓存目录');
    }
    final savePath = '$cacheDir/ezchat-update.apk';
    final downloadUrl = applyMirrorPrefix(apkUrl, mirrorPrefix);

    final dio = Dio(
      BaseOptions(
        connectTimeout: const Duration(seconds: 15),
        receiveTimeout: const Duration(minutes: 10),
        followRedirects: true,
      ),
    );
    await dio.download(
      downloadUrl,
      savePath,
      cancelToken: cancelToken,
      onReceiveProgress: onProgress,
    );
    return savePath;
  }

  /// 拉起安卓系统安装器；返回 "ok" / "need_permission" / "file_missing"。
  static Future<String> installApk(String filePath) async {
    final res = await _channel.invokeMethod<String>(
      'installApk',
      {'filePath': filePath},
    );
    return res ?? 'error';
  }
}
