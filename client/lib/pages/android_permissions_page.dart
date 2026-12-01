import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../providers/app_provider.dart';
import '../services/notification/platform_notifier.dart';

/// 安卓通知与后台守护权限一键体检引导页（文案通俗易懂，不向普通用户暴露 AI 概念）。
class AndroidPermissionsPage extends StatefulWidget {
  const AndroidPermissionsPage({super.key});

  @override
  State<AndroidPermissionsPage> createState() => _AndroidPermissionsPageState();
}

class _AndroidPermissionsPageState extends State<AndroidPermissionsPage>
    with WidgetsBindingObserver {
  AndroidPermissionStatus _status = const AndroidPermissionStatus.unsupported();
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _refresh();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // 用户在系统设置里授完权按返回键回到 App 时，自动刷新绿色勾选状态
    if (state == AppLifecycleState.resumed) {
      _refresh();
    }
  }

  Future<void> _refresh() async {
    setState(() => _loading = true);
    final status = await context.read<AppProvider>().notifier.checkPermissions();
    if (mounted) {
      setState(() {
        _status = status;
        _loading = false;
      });
    }
  }

  Future<void> _request(String type) async {
    await context.read<AppProvider>().notifier.requestPermission(type);
    await _refresh();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('通知与提醒权限体检')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                const Text(
                  '为确保不错过重要和紧急消息，请开启以下 3 项系统权限（平时采用低功耗长心跳守护，省电不打扰）：',
                  style: TextStyle(color: Colors.black54, fontSize: 14),
                ),
                const SizedBox(height: 16),
                _PermissionTile(
                  title: '1. 允许发送消息通知',
                  subtitle: '收到重要消息时在通知栏和锁屏响铃弹出',
                  granted: _status.notificationGranted,
                  onTap: () => _request('notification'),
                ),
                _PermissionTile(
                  title: '2. 忽略电池优化（允许后台守护）',
                  subtitle: '防止手机锁屏后把连接强行清理掉，错过紧急消息',
                  granted: _status.batteryOptimizationIgnored,
                  onTap: () => _request('battery'),
                ),
                _PermissionTile(
                  title: '3. 允许全屏提醒 / 悬浮窗权限',
                  subtitle: '遇到紧急消息时直接点亮屏幕全屏提醒',
                  granted: _status.overlayGranted,
                  onTap: () => _request('overlay'),
                ),
                const SizedBox(height: 12),
                OutlinedButton.icon(
                  onPressed: () => _request('app_settings'),
                  icon: const Icon(Icons.settings_applications_outlined),
                  label: const Text('打开系统应用详情（自启动 / Android 14+ 全屏通知）'),
                ),
                const SizedBox(height: 8),
                TextButton.icon(
                  onPressed: _refresh,
                  icon: const Icon(Icons.refresh),
                  label: const Text('重新检测权限状态'),
                ),
              ],
            ),
    );
  }
}

class _PermissionTile extends StatelessWidget {
  final String title;
  final String subtitle;
  final bool granted;
  final VoidCallback onTap;

  const _PermissionTile({
    required this.title,
    required this.subtitle,
    required this.granted,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: ListTile(
        leading: Icon(
          granted ? Icons.check_circle : Icons.error_outline,
          color: granted ? Colors.green : Colors.orange,
          size: 30,
        ),
        title: Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
        subtitle: Text(subtitle),
        trailing: granted
            ? const Text('已开启', style: TextStyle(color: Colors.green))
            : FilledButton.tonal(onPressed: onTap, child: const Text('去开启')),
      ),
    );
  }
}
