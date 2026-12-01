import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'core/storage.dart';
import 'pages/chat_page.dart';
import 'pages/home_page.dart';
import 'pages/login_page.dart';
import 'pages/urgent_alert_page.dart';
import 'providers/app_provider.dart';
import 'services/api_client.dart';
import 'services/notification/platform_notifier.dart';
import 'services/ws_service.dart';

final GlobalKey<NavigatorState> rootNavigatorKey = GlobalKey<NavigatorState>();

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final storage = await AppStorage.create();
  final provider = AppProvider(
    storage: storage,
    api: ApiClient(),
    ws: WsService(),
    notifier: createPlatformNotifier(),
  );

  void openFriendChatById(int senderId) {
    final match = provider.friends.where((f) => f.friendId == senderId).toList();
    if (match.isEmpty) return;
    rootNavigatorKey.currentState?.push(
      MaterialPageRoute<void>(builder: (_) => ChatPage(friend: match.first)),
    );
  }

  provider.onOpenFriendChat = openFriendChatById;
  provider.onShowUrgentScreen = (alert) {
    rootNavigatorKey.currentState?.push(
      MaterialPageRoute<void>(
        fullscreenDialog: true,
        builder: (_) => UrgentAlertPage(
          alert: alert,
          onViewChat: () => openFriendChatById(alert.senderId),
        ),
      ),
    );
  };

  await provider.init();

  runApp(
    ChangeNotifierProvider.value(
      value: provider,
      child: const EzChatApp(),
    ),
  );
}

class EzChatApp extends StatelessWidget {
  const EzChatApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'EzChat',
      navigatorKey: rootNavigatorKey,
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF2563EB)),
        useMaterial3: true,
      ),
      home: Consumer<AppProvider>(
        builder: (context, provider, _) {
          if (!provider.initialized) {
            return const Scaffold(
              body: Center(child: CircularProgressIndicator()),
            );
          }
          return provider.isLoggedIn ? const HomePage() : const LoginPage();
        },
      ),
    );
  }
}
