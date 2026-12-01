import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/friend_models.dart';
import '../providers/app_provider.dart';
import 'chat_page.dart';
import 'friend_requests_page.dart';
import 'settings_page.dart';

/// 主框架页面：底部三标签（聊天 / 好友请求 / 设置）并监听应用前后台切换。
class HomePage extends StatefulWidget {
  const HomePage({super.key});

  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> with WidgetsBindingObserver {
  int _tabIndex = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final provider = context.read<AppProvider>();
    provider.onAppLifecycleChanged(state == AppLifecycleState.resumed);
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
      body: IndexedStack(
        index: _tabIndex,
        children: [
          _FriendsTab(onTapFriend: _openChat),
          const FriendRequestsPage(),
          const SettingsPage(),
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
