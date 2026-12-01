/// 服务器地址规范化工具：支持自定义高位端口（如 https://x-x-x-x.sslip.io:18443）
/// 并自动将 HTTP/HTTPS 转换为对应的 WS/WSS 实时通道地址。
class UrlHelper {
  /// 清理用户输入的服务器地址，补全默认协议并去除末尾斜杠。
  static String normalizeBaseUrl(String raw) {
    var trimmed = raw.trim();
    if (trimmed.isEmpty) {
      return 'http://127.0.0.1:8000';
    }
    if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://')) {
      trimmed = 'https://$trimmed';
    }
    while (trimmed.endsWith('/')) {
      trimmed = trimmed.substring(0, trimmed.length - 1);
    }
    return trimmed;
  }

  /// 生成携带 JWT 令牌与设备 ID 的 WebSocket 连接地址（完整保留自定义端口）。
  static Uri buildWebSocketUri({
    required String baseUrl,
    required String token,
    required String deviceId,
  }) {
    final normalized = normalizeBaseUrl(baseUrl);
    final httpUri = Uri.parse(normalized);
    final wsScheme = httpUri.scheme == 'https' ? 'wss' : 'ws';
    return httpUri.replace(
      scheme: wsScheme,
      path: '/ws',
      queryParameters: {
        'token': token,
        'device_id': deviceId,
      },
    );
  }
}
