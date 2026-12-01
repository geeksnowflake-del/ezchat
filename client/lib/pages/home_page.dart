import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/friend_models.dart';
import '../providers/app_provider.dart';
import '../services/notification/platform_notifier.dart';
import 'android_permissions_page.dart';
import 'chat_page.dart';
import 'friend_requests_page.dart';
import 'settings_page.dart';

/// 主框架页面：底部三标签（聊天 / 好友请求 / 设置），监听前后台切换，
/// 并在安卓端登录进入后自动检测 3 项提醒权限（缺项时弹窗与顶部横幅引导开启）。
class HomePage extends StatefulWidget {
  const HomePage({super.key});

  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> with WidgetsBindingObserver {
  int _tabIndex = 0;
  AndroidPermissionStatus _permStatus =
      const AndroidPermissionStatus.unsupported();
  bool _permissionDialogShown = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _checkAndroidPermissions(showDialogIfMissing: true);
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final provider = context.read<AppProvider>();
    final resumed = state == AppLifecycleState.resumed;
    provider.onAppLifecycleChanged(resumed);
    if (resumed) {
      _checkAndroidPermissions(showDialogIfMissing: false);
    }
  }

  int _missingPermissionCount(AndroidPermissionStatus s) {
    if (!s.supported) return 0;
    var count = 0;
    if (!s.notificationGranted) count++;
    if (!s.batteryOptimizationIgnored) count++;
    if (!s.overlayGranted) count++;
    if (!s.fullScreenIntentGranted) count++;
    return count;
  }

  Future<void> _checkAndroidPermissions({
    required bool showDialogIfMissing,
  }) async {
    if (!mounted) return;
    final status =
        await context.read<AppProvider>().notifier.checkPermissions();
    if (!mounted) return;
    setState(() => _permStatus = status);

    if (showDialogIfMissing &&
        status.supported &&
        !status.allReady &&
        !_permissionDialogShown) {
      _permissionDialogShown = true;
      await _showPermissionPromptDialog(status);
    }
  }

  Future<void> _showPermissionPromptDialog(AndroidPermissionStatus s) async {
    final missingLines = <String>[
      if (!s.notificationGranted) '• 消息通知权限（重要消息弹窗响铃）',
      if (!s.batteryOptimizationIgnored) '• 忽略电池优化（防止锁屏后收不到消息）',
      if (!s.overlayGranted) '• 悬浮窗权限（亮屏刷别的软件时直接全屏盖屏提醒）',
      if (!s.fullScreenIntentGranted) '• 锁屏全屏通知权限（黑屏锁屏时直接亮屏提醒）',
    ];

    final go = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('开启提醒权限，不错过重要消息'),
        content: Text(
          '检测到以下权限尚未开启：\n\n${missingLines.join('\n')}\n\n'
          '只需花 10 秒点几下开启，平时低功耗守护不费电。',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('稍后再说'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('去一键开启'),
          ),
        ],
      ),
    );
    if (go == true && mounted) {
      await _openPermissionsPage();
    }
  }

  Future<void> _openPermissionsPage() async {
    await Navigator.of(context).push(
      MaterialPageRoute<void>(builder: (_) => const AndroidPermissionsPage()),
    );
    await _checkAndroidPermissions(showDialogIfMissing: false);
  }

  void _openChat(FriendItem friend) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(builder: (_) => ChatPage(friend: friend)),
    );
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    final pendingReqCount = provider.friendRequests.pendingIncomingCount;
    final missingCount = _missingPermissionCount(_permStatus);
    final titles = ['EzChat', '好友请求与添加', '设置'];

    return Scaffold(
      appBar: AppBar(
        title: Row(
          children: [
            Text(titles[_tabIndex]),
            const SizedBox(width: 8),
            Container(
              width: 9,
              height: 9,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: provider.wsConnected ? Colors.green : Colors.orange,
              ),
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: '刷新',
            icon: const Icon(Icons.refresh),
            onPressed: provider.refreshAll,
          ),
        ],
      ),
      body: Column(
        children: [
          if (missingCount > 0)
            Material(
              color: Colors.amber.shade100,
              child: InkWell(
                onTap: _openPermissionsPage,
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 14,
                    vertical: 9,
                  ),
                  child: Row(
                    children: [
                      Icon(
                        Icons.warning_amber_rounded,
                        size: 18,
                        color: Colors.amber.shade900,
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          '还有 $missingCount 项提醒权限未开启，可能错过紧急消息',
                          style: TextStyle(
                            fontSize: 13,
                            color: Colors.amber.shade900,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                      Text(
                        '去设置 ›',
                        style: TextStyle(
                          fontSize: 13,
                          color: Colors.amber.shade900,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          Expanded(
            child: IndexedStack(
              index: _tabIndex,
              children: [
                _FriendsTab(onTapFriend: _openChat),
                const FriendRequestsPage(),
                const SettingsPage(),
              ],
            ),
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        onDestinationSelected: (idx) => setState(() => _tabIndex = idx),
        destinations: [
          const NavigationDestination(
            icon: Icon(Icons.chat_bubble_outline),
            selectedIcon: Icon(Icons.chat_bubble),
            label: '聊天',
          ),
          NavigationDestination(
            icon: Badge(
              isLabelVisible: pendingReqCount > 0,
              label: Text('$pendingReqCount'),
              child: const Icon(Icons.person_add_outlined),
            ),
            selectedIcon: Badge(
              isLabelVisible: pendingReqCount > 0,
              label: Text('$pendingReqCount'),
              child: const Icon(Icons.person_add),
            ),
            label: '好友请求',
          ),
          const NavigationDestination(
            icon: Icon(Icons.settings_outlined),
            selectedIcon: Icon(Icons.settings),
            label: '设置',
          ),
        ],
      ),
    );
  }
}

class _FriendsTab extends StatelessWidget {
  final void Function(FriendItem friend) onTapFriend;

  const _FriendsTab({required this.onTapFriend});

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    final friends = provider.friends;

    return RefreshIndicator(
      onRefresh: provider.refreshAll,
      child: friends.isEmpty
          ? ListView(
              children: const [
                SizedBox(height: 120),
                Center(
                  child: Column(
                    children: [
                      Icon(Icons.people_outline, size: 56, color: Colors.grey),
                      SizedBox(height: 12),
                      Text(
                        '还没有好友，去“好友请求”页搜索账号添加吧',
                        style: TextStyle(color: Colors.grey),
                      ),
                    ],
                  ),
                ),
              ],
            )
          : ListView.separated(
              itemCount: friends.length,
              separatorBuilder: (_, _) => const Divider(height: 1),
              itemBuilder: (context, index) {
                final f = friends[index];
                return ListTile(
                  leading: CircleAvatar(
                    child: Text(f.nickname.characters.first),
                  ),
                  title: Text(
                    f.nickname,
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                  subtitle: Text(
                    f.lastMessagePreview ?? '@${f.username}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  trailing: f.unreadCount > 0
                      ? CircleAvatar(
                          radius: 11,
                          backgroundColor: Colors.red,
                          child: Text(
                            '${f.unreadCount > 99 ? "99+" : f.unreadCount}',
                            style: const TextStyle(
                              color: Colors.white,
                              fontSize: 11,
                            ),
                          ),
                        )
                      : null,
                  onTap: () => onTapFriend(f),
                );
              },
            ),
    );
  }
}
